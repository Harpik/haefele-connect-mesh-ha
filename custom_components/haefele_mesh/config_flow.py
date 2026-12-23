"""
Config flow for Häfele Connect Mesh integration.

Guides the user through:
1. Uploading the .connect file exported from the Häfele app
   (with a paste-text fallback for devices that can't upload files)
2. Confirming discovered devices

Also supports **reconfigure** from the integration's three-dot menu so
users can re-import their .connect file after adding / removing lights
in the Häfele app, without losing the persisted BT Mesh state (SEQ
counters, IV Index) that took minutes to be accepted by the mesh.

The Bluetooth adapter is managed by Home Assistant's core
`bluetooth` integration (including ESPHome Bluetooth Proxies),
so there is no adapter selection step here.
"""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components import file_upload
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

from .addressing import pick_initial_src
from .connect_parser import parse_connect_file
from .const import CONF_SEQ_STORE, DOMAIN, SEQ_STORE_PER_ENTRY
from .mesh_crypto import network_id_hex

_LOGGER = logging.getLogger(__name__)


def _read_uploaded_file(hass, file_id: str) -> str:
    """Read an uploaded .connect file. Must run in the executor."""
    with file_upload.process_uploaded_file(hass, file_id) as path:
        return path.read_text(encoding="utf-8")

_FIELD_FILE = "connect_file_upload"
_FIELD_TEXT = "connect_file_text"


class HaefeleConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle Häfele Connect Mesh configuration flow."""

    VERSION = 2
    MINOR_VERSION = 2

    def __init__(self) -> None:
        self._parsed_config: dict[str, Any] | None = None
        # Set when running async_step_reconfigure on an existing entry.
        self._reconfigure_entry: config_entries.ConfigEntry | None = None

    # ------------------------------------------------------------------
    # Step 1 — upload
    # ------------------------------------------------------------------

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 1: upload the .connect file (or paste its contents)."""
        errors: dict[str, str] = {}

        if user_input is not None:
            content = await self._read_input(user_input, errors)
            if content is not None:
                try:
                    parsed = await self.hass.async_add_executor_job(
                        parse_connect_file, content
                    )
                except ValueError as e:
                    _LOGGER.error("Failed to parse .connect file: %s", e)
                    errors["base"] = "invalid_config"
                except Exception as e:
                    _LOGGER.exception("Unexpected error parsing .connect: %s", e)
                    errors["base"] = "unknown"
                else:
                    # Outside the try: aborting is an exception too. The first
                    # check also finds an entry that has not been migrated yet
                    # (e.g. a disabled one), whose unique ID is the old one.
                    self._async_abort_entries_match(
                        {"network_key": parsed["network_key"]}
                    )
                    await self.async_set_unique_id(
                        network_id_hex(parsed["network_key"])
                    )
                    self._abort_if_unique_id_configured()
                    self._parsed_config = parsed
                    return await self.async_step_confirm()

        schema = vol.Schema(
            {
                vol.Optional(_FIELD_FILE): selector.FileSelector(
                    selector.FileSelectorConfig(accept="*/*")
                ),
                vol.Optional(_FIELD_TEXT): selector.TextSelector(
                    selector.TextSelectorConfig(multiline=True)
                ),
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    # ------------------------------------------------------------------
    # Reconfigure entry point (three-dot menu → Reconfigure)
    # ------------------------------------------------------------------

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Re-import a .connect file for an existing config entry.

        Preserves everything that's expensive to rebuild on the mesh side:
        the persisted SEQ counters (Store key `haefele_mesh_seq`) are
        untouched, and the IV Index learned live from Secure Network
        Beacons is not overwritten just because the new .connect export
        happens to carry an older number. We only refresh the node
        list, keys and groups — the rest of the state survives.
        """
        # Home Assistant exposes the entry being reconfigured on the flow.
        self._reconfigure_entry = self._get_reconfigure_entry()
        return await self.async_step_reconfigure_upload(user_input)

    async def async_step_reconfigure_upload(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Upload step for the reconfigure flow (identical shape to `user`)."""
        errors: dict[str, str] = {}

        if user_input is not None:
            content = await self._read_input(user_input, errors)
            if content is not None:
                try:
                    parsed = await self.hass.async_add_executor_job(
                        parse_connect_file, content
                    )
                except ValueError as e:
                    _LOGGER.error("Failed to parse .connect file: %s", e)
                    errors["base"] = "invalid_config"
                except Exception as e:
                    _LOGGER.exception("Unexpected error parsing .connect: %s", e)
                    errors["base"] = "unknown"
                else:
                    assert self._reconfigure_entry is not None
                    old_key = (
                        self._reconfigure_entry.data.get("network_key", "") or ""
                    ).lower()
                    new_key = (parsed.get("network_key") or "").lower()
                    if old_key and new_key and old_key != new_key:
                        # Different mesh network — refuse. The SEQ/IV
                        # state we have is meaningless against a
                        # different NetKey; making this a fresh entry
                        # is safer than silently re-keying.
                        errors["base"] = "different_network"
                    else:
                        self._parsed_config = parsed
                        return await self.async_step_reconfigure_confirm()

        schema = vol.Schema(
            {
                vol.Optional(_FIELD_FILE): selector.FileSelector(
                    selector.FileSelectorConfig(accept="*/*")
                ),
                vol.Optional(_FIELD_TEXT): selector.TextSelector(
                    selector.TextSelectorConfig(multiline=True)
                ),
            }
        )

        return self.async_show_form(
            step_id="reconfigure_upload",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_reconfigure_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Show a diff of what will change, then update the entry."""
        assert self._parsed_config is not None
        assert self._reconfigure_entry is not None

        old_data = dict(self._reconfigure_entry.data)
        old_nodes = {
            (n.get("mac") or "").upper(): n for n in old_data.get("nodes", []) or []
        }
        new_nodes = {
            (n.get("mac") or "").upper(): n
            for n in self._parsed_config.get("nodes", []) or []
        }
        added = sorted(k for k in new_nodes if k and k not in old_nodes)
        removed = sorted(k for k in old_nodes if k and k not in new_nodes)
        kept = sorted(k for k in new_nodes if k and k in old_nodes)

        if user_input is not None:
            # Preserve fields that live outside the .connect export
            # (src_address_base) and any future runtime-only keys. We
            # explicitly do NOT touch .storage/haefele_mesh_seq — the
            # coordinator will pick the persisted SEQ + IV Index up on
            # reload, so the mesh keeps accepting our frames.
            merged: dict[str, Any] = {
                **old_data,
                **self._parsed_config,
            }
            return self.async_update_reload_and_abort(
                self._reconfigure_entry,
                data=merged,
                reason="reconfigure_successful",
            )

        return self.async_show_form(
            step_id="reconfigure_confirm",
            data_schema=vol.Schema({}),
            description_placeholders={
                "added_count": str(len(added)),
                "removed_count": str(len(removed)),
                "kept_count": str(len(kept)),
                "added_list": ", ".join(
                    f"{new_nodes[m].get('name') or m}" for m in added
                ) or "—",
                "removed_list": ", ".join(
                    f"{old_nodes[m].get('name') or m}" for m in removed
                ) or "—",
                "iv_index": str(self._parsed_config.get("iv_index", 0)),
            },
        )

    async def _read_input(
        self,
        user_input: dict[str, Any],
        errors: dict[str, str],
    ) -> str | None:
        """Resolve the .connect payload from whichever field the user filled."""
        file_id = user_input.get(_FIELD_FILE)
        text = user_input.get(_FIELD_TEXT)

        if file_id:
            try:
                # process_uploaded_file does blocking I/O on enter and exit
                # (it rmtree()s the upload dir), so the whole block must run
                # in the executor, not just the read.
                return await self.hass.async_add_executor_job(
                    _read_uploaded_file, self.hass, file_id,
                )
            except Exception as e:  # noqa: BLE001
                _LOGGER.error("Failed to read uploaded file: %s", e)
                errors["base"] = "file_read_error"
                return None

        if text and text.strip():
            return text

        errors["base"] = "no_input"
        return None

    # ------------------------------------------------------------------
    # Step 2 — confirm
    # ------------------------------------------------------------------

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2: confirm discovered devices."""
        assert self._parsed_config is not None

        if user_input is not None:
            entry_data = {
                **self._parsed_config,
                "src_address_base": pick_initial_src(self._parsed_config),
                CONF_SEQ_STORE: SEQ_STORE_PER_ENTRY,
            }
            return self.async_create_entry(
                title="Häfele Connect Mesh",
                data=entry_data,
            )

        nodes = self._parsed_config.get("nodes", [])
        node_names = ", ".join(n["name"] for n in nodes)

        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema({}),
            description_placeholders={
                "node_count": str(len(nodes)),
                "node_names": node_names,
                "iv_index": str(self._parsed_config.get("iv_index", 0)),
            },
        )
