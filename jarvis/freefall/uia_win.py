"""Windows UI Automation reader and action planner, adapted from Freefall (MIT).

Translated from Freefall's `clients/windows/src/uia.rs` and `win/ax.rs`:
- Scoped strictly to the bound target window/process.
- Never reads values or children of password fields (`is_password`).
- Reads `ValuePattern.CurrentValue` only for plain `EDIT` / `COMBO_BOX` fields.
- Maps bounding boxes into captured frame pixels and produces Freefall `ElementTable`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import secrets
from typing import Any

from .elements import ACTIONABLE, ElementTable, LAYERS, MAX_ELEMENTS, _clean_text, parse_table

# UIA_*ControlTypeId values (from Freefall uia.rs)
CONTROL_BUTTON = 50000
CONTROL_CHECK_BOX = 50002
CONTROL_COMBO_BOX = 50003
CONTROL_EDIT = 50004
CONTROL_HYPERLINK = 50005
CONTROL_IMAGE = 50006
CONTROL_LIST_ITEM = 50007
CONTROL_MENU = 50009
CONTROL_MENU_ITEM = 50011
CONTROL_RADIO_BUTTON = 50013
CONTROL_SLIDER = 50015
CONTROL_SPINNER = 50016
CONTROL_TAB_ITEM = 50019
CONTROL_TEXT = 50020
CONTROL_TREE_ITEM = 50024
CONTROL_DATA_ITEM = 50029
CONTROL_DOCUMENT = 50030
CONTROL_SPLIT_BUTTON = 50031
CONTROL_WINDOW = 50032
CONTROL_PANE = 50033
CONTROL_TITLE_BAR = 50037

# UIA_*PropertyId values (from Freefall uia.rs)
PROP_BOUNDING_RECTANGLE = 30001
PROP_PROCESS_ID = 30002
PROP_RUNTIME_ID = 30000
_TOKEN_KEY = secrets.token_bytes(32)
PROP_CONTROL_TYPE = 30003
PROP_NAME = 30005
PROP_IS_ENABLED = 30010
PROP_AUTOMATION_ID = 30011
PROP_CLASS_NAME = 30012
PROP_HELP_TEXT = 30013
PROP_IS_PASSWORD = 30019
PROP_IS_OFFSCREEN = 30022
PROP_WINDOW_IS_MODAL = 30077
PROP_IS_DIALOG = 30174

CACHED_PROPERTIES = (
    PROP_RUNTIME_ID,
    PROP_BOUNDING_RECTANGLE,
    PROP_PROCESS_ID,
    PROP_CONTROL_TYPE,
    PROP_NAME,
    PROP_IS_ENABLED,
    PROP_AUTOMATION_ID,
    PROP_HELP_TEXT,
    PROP_IS_PASSWORD,
    PROP_IS_OFFSCREEN,
)
DIALOG_PROPERTIES = (PROP_CLASS_NAME, PROP_WINDOW_IS_MODAL, PROP_IS_DIALOG)

DIALOG_CLASS = "#32770"
MAX_VALUE_CHARS = 200
MAX_NODES = 3000
MAX_DEPTH = 40

# Map Windows UIA normalized roles to actionable roles for ElementTable.
WIN_ACTIONABLE_ROLES = {
    "button",
    "checkbox",
    "radio",
    "menuitem",
    "link",
    "tab",
    "field",
    "document",
    "combobox",
    "cell",
    "row",
    "slider",
}


def role(control_type: int) -> str:
    return {
        CONTROL_BUTTON: "button",
        CONTROL_SPLIT_BUTTON: "button",
        CONTROL_EDIT: "field",
        CONTROL_DOCUMENT: "document",
        CONTROL_HYPERLINK: "link",
        CONTROL_TAB_ITEM: "tab",
        CONTROL_MENU_ITEM: "menuitem",
        CONTROL_DATA_ITEM: "cell",
        CONTROL_LIST_ITEM: "row",
        CONTROL_TREE_ITEM: "row",
        CONTROL_CHECK_BOX: "checkbox",
        CONTROL_RADIO_BUTTON: "radio",
        CONTROL_COMBO_BOX: "combobox",
        CONTROL_SLIDER: "slider",
        CONTROL_SPINNER: "slider",
        CONTROL_TEXT: "text",
        CONTROL_IMAGE: "image",
        CONTROL_WINDOW: "window",
    }.get(control_type, "group")


def reads_value(control_type: int, is_password: bool, under_password: bool) -> bool:
    """Only plain text/combo fields; never password fields or their subtrees."""
    return (not is_password) and (not under_password) and control_type in (CONTROL_EDIT, CONTROL_COMBO_BOX)


def clip_value(value: str) -> str:
    return value[:MAX_VALUE_CHARS]


def frame_rect(
    screen_rect: tuple[float, float, float, float],
    region: tuple[float, float, float, float],
    frame_size: tuple[int, int],
) -> list[int]:
    """Map screen rect (x, y, w, h) relative to captured window region into frame pixels."""
    rx, ry, rw, rh = region
    fw, fh = frame_size
    if rw <= 0 or rh <= 0:
        return [0, 0, 0, 0]
    sx = fw / rw
    sy = fh / rh
    return [
        round((screen_rect[0] - rx) * sx),
        round((screen_rect[1] - ry) * sy),
        round(screen_rect[2] * sx),
        round(screen_rect[3] * sy),
    ]


@dataclass
class Patterns:
    invoke: bool = False
    toggle: bool = False
    selection_item: bool = False
    expand_collapse: bool = False
    value: bool = False
    default_action: bool = False


@dataclass
class UiaElement:
    handle: int = 0
    control_type: int = 0
    name: str = ""
    automation_id: str = ""
    help_text: str = ""
    value: str | None = None
    is_enabled: bool = False
    is_password: bool = False
    process_id: int = 0
    rect: list[int] = field(default_factory=lambda: [0, 0, 0, 0])
    class_name: str = ""
    is_dialog: bool = False
    is_modal: bool = False
    patterns: Patterns = field(default_factory=Patterns)
    children: list["UiaElement"] = field(default_factory=list)
    native_token: bytes | None = field(default=None, repr=False)
    is_offscreen: bool = False


def _control_token(element, pid):
    """Opaque for the lifetime of this process. Never expose a raw UIA ID."""
    try:
        parts = tuple(element.GetCachedPropertyValue(PROP_RUNTIME_ID))
    except Exception:
        return None
    if not 1 <= len(parts) <= 64 or any(type(part) is not int for part in parts):
        return None
    return hashlib.blake2b(repr((pid, parts)).encode('ascii'), key=_TOKEN_KEY, digest_size=16).digest()


def is_dialog(el: UiaElement) -> bool:
    return bool(el.is_dialog or el.is_modal or (el.control_type == CONTROL_WINDOW and el.class_name == DIALOG_CLASS))


def _dialog_text(el: UiaElement) -> str:
    parts: list[str] = []
    if el.name.strip():
        parts.append(el.name.strip())
    for child in el.children:
        if (child.process_id == el.process_id and not child.is_password and not child.is_offscreen
                and role(child.control_type) == "text" and child.name.strip()):
            parts.append(child.name.strip())
    return " ".join(parts)[:MAX_VALUE_CHARS]


def flatten_uia_elements(
    roots: list[UiaElement],
    *,
    target_pid: int,
    frame_size: tuple[int, int],
    table_id: str = "uia-1",
    frame_seq: int = 1,
) -> ElementTable:
    """Convert UiaElement trees into a sanitized Freefall ElementTable."""
    fw, fh = frame_size
    entries: list[dict[str, Any]] = []
    tokens = {}
    overlays = []
    next_id = 1

    def walk(el: UiaElement, ancestor: str = "", dialog: str = "", layer: str = "",
             caption: bool = False) -> None:
        nonlocal next_id
        if el.is_password or el.is_offscreen or el.process_id != target_pid:
            return
        # Window-manager buttons and system menus are outside the document.
        # Still collect overlay roots below them to block obscured targets.
        caption = caption or el.control_type == CONTROL_TITLE_BAR
        cur_dialog = dialog
        cur_layer = layer
        if is_dialog(el):
            cur_dialog = _dialog_text(el) or el.name.strip()
            cur_layer = "dialog"
            overlays.append((cur_layer, el.native_token))
        elif el.control_type == CONTROL_MENU and el.rect[2] > 0 and el.rect[3] > 0:
            cur_layer = "menu"
            overlays.append((cur_layer, el.native_token))

        el_role = role(el.control_type)
        x, y, w, h = el.rect
        cx, cy = x + w // 2, y + h // 2
        title = _clean_text(el.name)
        label = _clean_text(el.help_text)
        ident = _clean_text(el.automation_id)
        val = None if el.is_password else _clean_text(el.value)

        if not caption and el_role in WIN_ACTIONABLE_ROLES and w > 0 and h > 0 and 0 <= cx < fw and 0 <= cy < fh:
            if title or label or ident or val or el_role in ("field", "combobox"):
                item: dict[str, Any] = {
                    "n": next_id,
                    "role": el_role,
                    "x": int(x),
                    "y": int(y),
                    "w": int(w),
                    "h": int(h),
                    "enabled": bool(el.is_enabled),
                }
                if title:
                    item["title"] = title
                if label:
                    item["label"] = label
                if ident:
                    item["id"] = ident
                if val is not None:
                    item["value"] = val
                if not (title or label or ident) and ancestor:
                    item["ancestor"] = ancestor
                if cur_dialog:
                    item["dialog"] = cur_dialog
                if cur_layer in LAYERS:
                    item["layer"] = cur_layer
                if el.native_token:
                    tokens[next_id] = el.native_token
                entries.append(item)
                next_id += 1

        next_ancestor = title or ancestor
        for child in el.children:
            if len(entries) >= MAX_ELEMENTS:
                break
            walk(child, ancestor=next_ancestor, dialog=cur_dialog, layer=cur_layer, caption=caption)

    for root in roots:
        walk(root)
        if len(entries) >= MAX_ELEMENTS:
            break

    # Prioritize dialog/overlay controls and enabled controls, matching Freefall.
    entries.sort(key=lambda e: (0 if e.get("layer") else 1, 0 if e.get("enabled", True) else 1, e["n"]))
    ordered_tokens = {i: tokens[item["n"]] for i, item in enumerate(entries, 1) if item["n"] in tokens}
    for idx, item in enumerate(entries, 1):
        item["n"] = idx

    table = parse_table(
        {
            "table": table_id,
            "frame_seq": frame_seq,
            "frame": [fw, fh],
            "elements": entries[:MAX_ELEMENTS],
            # Traversal stops at the cap, so uniqueness cannot be guaranteed here.
            "truncated": len(entries) >= MAX_ELEMENTS,
        }
    )
    table.native_tokens = ordered_tokens
    table.overlays = tuple(overlays)
    return table


def locate(roots: list[UiaElement], el: dict[str, Any], *, target_pid: int) -> UiaElement | None:
    """Re-verify that a picked ElementTable row still exists at the same role/name/rect."""

    def close(a: int, b: int) -> bool:
        return abs(a - b) <= 1

    def walk(node: UiaElement) -> UiaElement | None:
        if (node.is_password or node.is_offscreen or node.control_type == CONTROL_TITLE_BAR
                or node.process_id != target_pid):
            return None
        if (
            role(node.control_type) == el.get("role")
            and _clean_text(node.name) == el.get("title")
            and _clean_text(node.help_text) == el.get("label")
            and _clean_text(node.automation_id) == el.get("id")
            and close(node.rect[0], int(el["x"]))
            and close(node.rect[1], int(el["y"]))
            and close(node.rect[2], int(el["w"]))
            and close(node.rect[3], int(el["h"]))
        ):
            return node
        for child in node.children:
            found = walk(child)
            if found is not None:
                return found
        return None

    for root in roots:
        found = walk(root)
        if found is not None:
            return found
    return None


def plan_act(
    el: UiaElement,
    action: str,
    *,
    text: str | None = None,
    current: str | None = None,
    background: bool = False,
) -> tuple[str, str | None]:
    """Choose a UIA pattern for ('press' | 'focus' | 'insert'), adapted from Freefall uia.rs."""
    if el.is_password:
        raise ValueError("bad_command: secure text fields are never read or typed by element")

    el_role = role(el.control_type)
    is_field = el_role in ("field", "combobox", "document")
    if background:
        if action == "focus" or (action == "press" and is_field):
            raise ValueError(
                "background_focus: focusing would steal the foreground in Background mode; "
                "use coordinates or Drive mode"
            )

    p = el.patterns
    if action == "focus":
        return "focus", None
    if action == "press":
        if p.invoke:
            return "invoke", None
        if p.toggle:
            return "toggle", None
        if p.selection_item:
            return "select", None
        if p.expand_collapse:
            return "expand", None
        if is_field:
            return "focus", None
        if p.default_action:
            return "default_action", None
        raise ValueError("bad_command: element has no press action")
    if action == "insert":
        if not p.value:
            raise ValueError("bad_command: element takes no text")
        if current is None:
            raise ValueError("bad_command: could not read the current field value")
        return "set_value", f"{current}{text or ''}"
    raise ValueError(f"unsupported UIA action: {action!r}")


class WinUiaReader:
    """Live Windows UI Automation inspector scoped to one selected HWND + PID."""

    def __init__(self) -> None:
        import comtypes
        import comtypes.client

        comtypes.CoInitialize()
        self._uninitialize = comtypes.CoUninitialize
        self._live_elements: list[Any] = []
        self._last_roots: list[UiaElement] = []
        try:
            self._initialize(comtypes.client)
        except Exception:
            self.close()
            raise

    def _initialize(self, client) -> None:
        self._uia_mod = client.GetModule("UIAutomationCore.dll")
        self._uia = client.CreateObject(
            "{ff48dba4-60ef-4201-aa87-54103eef594e}",
            interface=self._uia_mod.IUIAutomation,
        )
        cache = self._uia.CreateCacheRequest()
        for prop_id in CACHED_PROPERTIES:
            cache.AddProperty(prop_id)
        for prop_id in DIALOG_PROPERTIES:
            try:
                cache.AddProperty(prop_id)
            except Exception:
                pass
        cache.TreeScope = self._uia_mod.TreeScope_Subtree
        cache.TreeFilter = self._uia.ControlViewCondition
        self._cache = cache

    def close(self):
        """Release cached interfaces on their creating thread before uninitializing COM."""
        if self._uninitialize is not None:
            self._last_roots.clear()
            self._live_elements.clear()
            self._cache = self._uia = None
            release, self._uninitialize = self._uninitialize, None
            release()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def read_window(
        self,
        hwnd: int,
        target_pid: int,
        *,
        frame_size: tuple[int, int],
        table_id: str = "uia-1",
        frame_seq: int = 1,
    ) -> ElementTable:
        import win32gui
        import win32process

        self._live_elements.clear()
        self._last_roots.clear()
        self._incomplete = False
        if not win32gui.IsWindow(hwnd):
            raise RuntimeError("uia: selected window is no longer available")
        _, actual_pid = win32process.GetWindowThreadProcessId(hwnd)
        if actual_pid != target_pid:
            raise RuntimeError("uia: selected window changed processes")

        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        region = (float(left), float(top), float(max(1, right - left)), float(max(1, bottom - top)))

        root_el = self._uia.ElementFromHandleBuildCache(hwnd, self._cache)
        root_node = self._read_node(root_el, region, frame_size, under_password=False, depth=0)
        self._last_roots = [root_node]
        table = flatten_uia_elements(
            self._last_roots,
            target_pid=target_pid,
            frame_size=frame_size,
            table_id=table_id,
            frame_seq=frame_seq,
        )
        if self._incomplete:
            table.truncated = True
        return table

    def _read_node(
        self,
        el: Any,
        region: tuple[float, float, float, float],
        frame_size: tuple[int, int],
        *,
        under_password: bool,
        depth: int,
    ) -> UiaElement:
        try:
            control_type = int(el.CachedControlType)
        except Exception:
            control_type = 0
        try:
            is_password = bool(el.CachedIsPassword)
        except Exception:
            is_password = True
        try:
            r = el.CachedBoundingRectangle
            rect = frame_rect((float(r.left), float(r.top), float(r.right - r.left), float(r.bottom - r.top)), region, frame_size)
        except Exception:
            rect = [0, 0, 0, 0]

        def _cached_str(attr: str) -> str:
            try:
                val = getattr(el, attr)
                return str(val) if val is not None else ""
            except Exception:
                return ""

        def _cached_bool(prop_id: int) -> bool:
            try:
                return bool(el.GetCachedPropertyValue(prop_id))
            except Exception:
                return False

        try:
            pid = int(el.CachedProcessId)
        except Exception:
            pid = 0
        try:
            enabled = bool(el.CachedIsEnabled)
        except Exception:
            enabled = False

        node = UiaElement(
            native_token=None if is_password or under_password else _control_token(el, pid),
            handle=len(self._live_elements),
            control_type=control_type,
            name=_cached_str("CachedName"),
            automation_id=_cached_str("CachedAutomationId"),
            help_text=_cached_str("CachedHelpText"),
            is_enabled=enabled,
            is_password=is_password,
            is_offscreen=_cached_bool(PROP_IS_OFFSCREEN),
            process_id=pid,
            rect=rect,
            class_name=_cached_str("CachedClassName"),
            is_dialog=_cached_bool(PROP_IS_DIALOG),
            is_modal=_cached_bool(PROP_WINDOW_IS_MODAL),
        )
        self._live_elements.append(el)

        if reads_value(control_type, is_password, under_password):
            try:
                pat = el.GetCurrentPatternAs(
                    self._uia_mod.UIA_ValuePatternId,
                    self._uia_mod.IUIAutomationValuePattern,
                )
                if pat is not None:
                    node.value = clip_value(str(pat.CurrentValue or ""))
            except Exception:
                pass

        if is_password or under_password:
            return node
        if depth >= MAX_DEPTH or len(self._live_elements) >= MAX_NODES:
            self._incomplete = True
        else:
            try:
                children = el.GetCachedChildren()
                # comtypes may return a null interface pointer for a leaf.
                count = int(children.Length) if children else 0
            except Exception:
                self._incomplete = True
                children = None
                count = 0
            for idx in range(count):
                if len(self._live_elements) >= MAX_NODES:
                    self._incomplete = True
                    break
                try:
                    child_el = children.GetElement(idx)
                except Exception:
                    self._incomplete = True
                    continue
                node.children.append(
                    self._read_node(
                        child_el,
                        region,
                        frame_size,
                        under_password=under_password or is_password,
                        depth=depth + 1,
                    )
                )
        return node
