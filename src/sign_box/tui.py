"""Interactive terminal view over the normal CLI operations."""

import os
import re
import subprocess
import tomllib
import unicodedata
from dataclasses import dataclass
from typing import ClassVar
from urllib.parse import urlsplit

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Input, OptionList, Static
from textual.widgets.option_list import Option
from textual.worker import Worker, WorkerState

from sign_box import ipcheck, routing, runtime
from sign_box.cli import VERSION, current_routing, finish_apply, prepare_apply, probe_failure, sync
from sign_box.storage import read_json

DEFAULT_PALETTE = {"accent": "#89b4fa", "success": "#a6e3a1", "error": "#f38ba8", "pending": "#f9e2af"}
NERD_ICONS = {"status": "󰖂", "group_open": "", "group_closed": ""}
PLAIN_ICONS = {"status": "", "group_open": "[-]", "group_closed": "[+]"}


@dataclass(frozen=True)
class Settings:
    colors: bool = True
    nerd_icons: bool = True
    ip_url: str = "https://api.ipify.org/"
    palette: dict | None = None
    icons: dict[str, str] | None = None

    @classmethod
    def load(cls, paths):
        path = paths.config / "tui.toml"
        if not path.is_file():
            return cls()
        with path.open("rb") as file:
            data = tomllib.load(file)
        colors, nerd_icons = data.get("colors", True), data.get("nerd_icons", True)
        palette = data.get("palette", {})
        icons = data.get("icons", {})
        url = data.get("ip_url", cls.ip_url)
        if type(colors) is not bool or type(nerd_icons) is not bool:
            raise ValueError("tui.toml: colors and nerd_icons must be true or false.")
        if not isinstance(palette, dict) or any(
            key not in DEFAULT_PALETTE
            or not isinstance(value, str)
            or not re.fullmatch(r"#[0-9a-fA-F]{6}", value)
            for key, value in palette.items()
        ):
            raise ValueError("tui.toml: palette entries must use known keys and #RRGGBB colors.")
        if not isinstance(icons, dict) or any(
            key not in NERD_ICONS
            or not isinstance(value, str)
            or any(unicodedata.category(char) in {"Cc", "Zl", "Zp"} for char in value)
            for key, value in icons.items()
        ):
            raise ValueError(
                "tui.toml: icons accepts single-line strings for status, group_open and group_closed."
            )
        if not isinstance(url, str) or (
            url and (urlsplit(url).scheme != "https" or not urlsplit(url).hostname)
        ):
            raise ValueError("tui.toml: ip_url must be an HTTPS URL or an empty string.")
        return cls(colors=colors, nerd_icons=nerd_icons, ip_url=url, palette=palette, icons=icons)

    def icon_prefix(self, key):
        defaults = NERD_ICONS if self.nerd_icons else PLAIN_ICONS
        icon = (self.icons or {}).get(key, defaults[key])
        return f"{icon} " if icon else ""


@dataclass(frozen=True)
class Profile:
    identifier: str
    label: str
    config: dict

    @property
    def proxy(self):
        return runtime.outbound(self.config)

    @property
    def group(self):
        return self.identifier.split("/")[0] if "/" in self.identifier else ""


def active_outbound():
    try:
        return runtime.outbound(read_json(runtime.LIVE))
    except (FileNotFoundError, PermissionError):
        return {}


def latency(result):
    if result is None:
        return "—"
    if result.ok:
        return f"{result.milliseconds} ms"
    return {
        "timeout": "Timeout",
        "relay-required": "Set up relay",
        "relay-unavailable": "Relay down",
    }.get(result.status, "Failed")


class ApplyConfirm(ModalScreen[bool]):
    BINDINGS: ClassVar = [Binding("escape,q", "cancel", "Cancel"), Binding("y", "accept", "Apply")]

    def __init__(self, label):
        super().__init__()
        self.label = label

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            yield Static(Text(f"Apply {self.label}?"), classes="dialog-title")
            yield Static("May prompt for sudo.", classes="dialog-hint")
            with Horizontal(classes="dialog-actions"):
                yield Button("Cancel", id="cancel", compact=True)
                yield Button("Apply", id="accept", variant="primary", compact=True)

    def on_mount(self):
        self.query_one("#cancel", Button).focus()

    def on_button_pressed(self, event: Button.Pressed):
        self.dismiss(event.button.id == "accept")

    def action_cancel(self):
        self.dismiss(False)

    def action_accept(self):
        self.dismiss(True)


class ChoiceDialog(ModalScreen[str | tuple[str, ...] | None]):
    hint = "Enter Select · Esc Cancel"
    BINDINGS: ClassVar = [
        Binding("escape", "cancel", "Cancel"),
        Binding("j", "move(1)", "Down"),
        Binding("k", "move(-1)", "Up"),
    ]

    def __init__(self, title, options):
        super().__init__()
        self.title = title
        self.options = options

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog choice-dialog"):
            yield Static(self.title, classes="dialog-title")
            yield OptionList(*self.options, compact=True)
            yield Static(self.hint, classes="dialog-hint")

    def on_mount(self):
        options = self.query_one(OptionList)
        options.highlighted = 0
        options.focus()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected):
        self.select_option(event)

    def select_option(self, event: OptionList.OptionSelected):
        self.dismiss(event.option_id)

    def action_move(self, delta):
        options = self.query_one(OptionList)
        if delta > 0:
            options.action_cursor_down()
        else:
            options.action_cursor_up()

    def action_cancel(self):
        self.dismiss(None)


class AddChoice(ChoiceDialog):
    def __init__(self):
        super().__init__("Add", [Option("Subscription", id="sub"), Option("Config from link", id="config")])


class RoutingChoice(ChoiceDialog):
    hint = "Enter Toggle · a Apply · Esc Cancel"
    BINDINGS: ClassVar = [
        Binding("space", "toggle", "Toggle"),
        Binding("a", "apply_groups", "Apply"),
    ]

    def __init__(self, names, selected):
        self.selected = set(selected)
        super().__init__("Routing groups", [Option(self.prompt(name), id=name) for name in names])

    def prompt(self, name):
        return Text(f"[{'x' if name in self.selected else ' '}] {name}")

    def action_toggle(self):
        self.query_one(OptionList).action_select()

    def select_option(self, event: OptionList.OptionSelected):
        name = event.option_id
        self.selected.symmetric_difference_update({name})
        event.option_list.replace_option_prompt(name, self.prompt(name))

    def action_apply_groups(self):
        self.dismiss(tuple(sorted(self.selected)))


class AddLink(ModalScreen[str | None]):
    BINDINGS: ClassVar = [Binding("escape", "back", "Back")]

    def __init__(self, paths, kind):
        super().__init__()
        self.paths = paths
        self.kind = kind
        self.saving = False

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog"):
            subscription = self.kind == "sub"
            yield Static("Add subscription" if subscription else "Add profile", classes="dialog-title")
            placeholder = "HTTPS subscription URL" if subscription else "VLESS or Hysteria2 link"
            yield Input(placeholder=placeholder, password=True, id="add-link", compact=True)
            yield Static(id="add-result", markup=False)
            with Horizontal(classes="dialog-actions"):
                yield Button("Back", id="add-back", compact=True)
                yield Button("Save", id="add-save", variant="primary", compact=True)

    def on_mount(self):
        self.query_one(Input).focus()

    def on_input_submitted(self, event: Input.Submitted):
        event.stop()
        self.save()

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "add-save":
            self.save()
        else:
            self.action_back()

    def save(self):
        if self.saving:
            return
        field = self.query_one(Input)
        link = field.value.strip()
        message = self.query_one("#add-result", Static)
        message.display = True
        if not link:
            message.update("Paste a link to continue.")
            return
        self.saving = True
        message.update("Saving…")
        field.disabled = True
        save = self.paths.add_subscription if self.kind == "sub" else self.paths.add_profile
        self.run_worker(lambda: save(link), thread=True, exit_on_error=False)

    def on_worker_state_changed(self, event: Worker.StateChanged):
        if event.state == WorkerState.SUCCESS:
            self.dismiss(event.worker.result)
        elif event.state == WorkerState.ERROR:
            self.saving = False
            field = self.query_one(Input)
            field.disabled = False
            field.focus()
            self.query_one("#add-result", Static).update(str(event.worker.error))

    def action_back(self):
        if not self.saving:
            self.dismiss(None)


class IPCheckDialog(ModalScreen[None]):
    BINDINGS: ClassVar = [Binding("escape,q", "close", "Close")]

    def __init__(self, paths, profile):
        super().__init__()
        self.paths = paths
        self.profile = profile

    def compose(self) -> ComposeResult:
        with Vertical(classes="dialog ip-dialog"):
            yield Static("IPv4 check", classes="dialog-title")
            with VerticalScroll(id="ip-scroll"):
                yield Static("Checking…", id="ip-report", markup=False)
            with Horizontal(classes="dialog-actions"):
                yield Button("Close", id="ip-close", compact=True)

    def on_mount(self):
        self.query_one("#ip-scroll").focus()
        self.run_worker(self.check, thread=True, exit_on_error=False)

    def check(self):
        if self.profile is None:
            return ipcheck.check(self.paths)
        return ipcheck.check(self.paths, self.profile.identifier, self.profile.config)

    def on_worker_state_changed(self, event: Worker.StateChanged):
        if event.state == WorkerState.SUCCESS:
            self.query_one("#ip-report", Static).update(str(event.worker.result))
        elif event.state == WorkerState.ERROR:
            self.query_one("#ip-report", Static).update(f"Check failed: {event.worker.error}")

    def on_button_pressed(self, _event: Button.Pressed):
        self.action_close()

    def action_close(self):
        self.dismiss()


class SignBoxApp(App):
    TITLE = "signboxtools"
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    Screen { layout: vertical; }
    #overview { height: 6; padding: 0 1; border-bottom: solid $primary; }
    #profiles { height: 1fr; margin: 0 1; }
    #profiles > .datatable--cursor { text-style: reverse bold; }
    #search { display: none; }
    #search.visible { display: block; height: 3; margin: 0 1; }
    #notice { height: 1; padding: 0 1; text-style: bold; }
    #footer { border-top: solid $primary; height: 2; padding: 0 1; }
    #keys { width: 1fr; height: 1; }
    #version { width: auto; height: 1; color: $text-muted; }
    ApplyConfirm, ChoiceDialog, AddLink, IPCheckDialog { align: center middle; }
    .dialog {
        width: 46;
        max-width: 94%;
        height: auto;
        border: round $primary;
        padding: 0 1;
        background: $surface;
    }
    .choice-dialog { width: 30; }
    RoutingChoice .choice-dialog { width: 44; }
    .ip-dialog { width: 66; max-height: 90%; }
    #ip-scroll { height: auto; max-height: 65vh; }
    .dialog-title { text-style: bold; }
    .dialog-hint { color: $text-muted; }
    .dialog OptionList, .dialog OptionList:focus {
        height: auto;
        max-height: 8;
        border: none;
        padding: 0;
        background: transparent;
    }
    .dialog OptionList > .option-list--option-highlighted { text-style: bold reverse; }
    .dialog-actions { height: 1; align-horizontal: right; }
    .dialog Button { border: none; height: 1; min-width: 0; width: auto; padding: 0 1; margin-left: 1; }
    .dialog Button:focus { text-style: bold reverse; }
    #add-link, #add-link:focus { height: 1; border: none; padding: 0 1; background: $boost; }
    #add-result { display: none; height: auto; }
    """
    BINDINGS: ClassVar = [
        Binding("j,down", "move(1)", "Down"),
        Binding("k,up", "move(-1)", "Up"),
        Binding("h,left", "collapse", "Collapse"),
        Binding("l,right", "expand", "Expand"),
        Binding("enter", "activate_row", "Apply / Toggle group", priority=True),
        Binding("/", "search", "Search"),
        Binding("p", "ping", "Ping"),
        Binding("i", "ip_check", "IP check"),
        Binding("a", "add", "Add"),
        Binding("r", "refresh_subscription", "Refresh"),
        Binding("t", "choose_routing", "Routing"),
        Binding("s", "toggle_service", "Start / Stop"),
        Binding("q", "quit", "Quit"),
        Binding("escape", "escape", "Back", priority=True),
    ]

    def __init__(self, paths, settings):
        # Textual consults NO_COLOR when creating its render filters.
        previous_color = os.environ.get("NO_COLOR")
        if not settings.colors:
            os.environ["NO_COLOR"] = "1"
        try:
            super().__init__(ansi_color=True if not settings.colors or previous_color is not None else None)
        finally:
            if previous_color is None:
                os.environ.pop("NO_COLOR", None)
            else:
                os.environ["NO_COLOR"] = previous_color
        self.paths = paths
        self.settings = settings
        self.palette = DEFAULT_PALETTE | (settings.palette or {})
        self.profiles = {}
        self.subscriptions = set()
        self.collapsed = set()
        self.probes = {}
        self.jobs = {}
        self.search_before = ""
        self.filter_text = ""
        self.service = "Checking…"
        self.current_ip = "Checking…" if settings.ip_url else "—"
        self.system_probe = None
        self.live_proxy = {}
        self.routing_name = routing.BASE
        self.search_open = False
        self.applying = False

    def compose(self) -> ComposeResult:
        yield Static(id="overview")
        yield Input(placeholder="Filter by name, ID, endpoint, or subscription", id="search")
        yield DataTable(id="profiles", cursor_type="row", zebra_stripes=True)
        yield Static(id="notice", markup=False)
        with Horizontal(id="footer"):
            yield Static(id="keys", markup=False)
            yield Static(f"v{VERSION}", id="version", markup=False)

    @property
    def table(self):
        return self.query_one("#profiles", DataTable)

    def on_mount(self):
        self.table.add_column("Profile", key="name")
        self.table.add_column("Protocol", key="type")
        self.table.add_column("Ping", key="ping")
        self.table.focus()
        self.reload_profiles()
        self.render_overview()
        self.refresh_overview()

    def style(self, text, kind="accent"):
        return Text(text, style=f"bold {self.palette[kind]}" if not self.no_color else "bold")

    def render_overview(self):
        installed = self.installed_profile()
        endpoint = self.live_proxy
        name = installed.label if installed else endpoint.get("server", "—")
        status = self.service.capitalize()
        if self.system_probe is not None:
            status += " · HTTPS OK" if self.system_probe.ok else " · HTTPS failed"
        kind = "pending" if self.system_probe is None else "success" if self.system_probe.ok else "error"
        lines = Text()
        icon = self.settings.icon_prefix("status")
        for label, value in (
            ("Status", status),
            ("IP", self.current_ip),
            ("Ping", latency(self.system_probe)),
            ("VPN", name),
            ("Routing", self.routing_name),
        ):
            lines.append(f"{icon if label == 'Status' else ''}{label:7} ")
            lines.append_text(self.style(value, kind if label == "Status" else "accent"))
            lines.append("\n")
        lines.rstrip()
        self.query_one("#overview", Static).update(lines)

    def installed_profile(self):
        matches = [
            item for item in self.profiles.values() if runtime.same_outbound(item.proxy, self.live_proxy)
        ]
        return matches[0] if len(matches) == 1 else None

    def selected(self):
        if not self.table.row_count:
            return ""
        return self.table.coordinate_to_cell_key(self.table.cursor_coordinate).row_key.value

    def reload_profiles(self):
        try:
            self.subscriptions = set(self.paths.subscriptions())
            self.profiles = {
                identifier: Profile(identifier, label or identifier, config)
                for identifier, label, config in self.paths.profiles()
            }
        except (OSError, ValueError, KeyError) as error:
            self.notice(f"Could not load profiles: {error}")
        self.probes = {key: value for key, value in self.probes.items() if key in self.profiles}
        self.render_profiles()
        self.render_overview()

    def render_profiles(self, target=None):
        target = target or self.selected()
        previous = self.table.cursor_row
        self.table.clear()
        groups = {key: [] for key in sorted(self.subscriptions)}
        query = self.filter_text.casefold()
        for item in self.profiles.values():
            proxy = item.proxy
            searchable = f"{item.identifier} {item.label} {proxy.get('server', '')}"
            if query in searchable.casefold():
                groups.setdefault(item.group, []).append(item)
        active = self.installed_profile() if self.service == "active" else None
        visible = []
        for group, profiles in sorted(groups.items()):
            if query and not profiles:
                continue
            key = "group:" + group
            is_open = group not in self.collapsed or bool(query)
            icon = self.settings.icon_prefix("group_open" if is_open else "group_closed")
            refreshing = ("sync", group) in self.jobs.values()
            title = group or "Local profiles"
            self.table.add_row(self.style(icon + title), "", "Refreshing…" if refreshing else "", key=key)
            visible.append(key)
            if not is_open:
                continue
            for item in profiles:
                name = "  " + item.label
                if active == item:
                    name += " · active"
                pending = ("ping", item.identifier) in self.jobs.values()
                result = self.probes.get(item.identifier)
                ping = self.style("Testing…", "pending") if pending else Text(latency(result))
                if result is not None and not pending:
                    ping = self.style(latency(result), "success" if result.ok else "error")
                label = Text(name)
                label.truncate(42, overflow="ellipsis")
                self.table.add_row(label, item.proxy.get("type", "—"), ping, key=item.identifier)
                visible.append(item.identifier)
        if visible:
            index = visible.index(target) if target in visible else min(previous, len(visible) - 1)
            self.table.move_cursor(row=index, animate=False)
        self.render_keys()

    def render_keys(self):
        key = self.selected()
        toggle = {"active": "s Stop", "inactive": "s Start", "failed": "s Start"}
        keys = [
            "a Add",
            "t Routing",
            "i IP",
            toggle.get(self.service, "s Start / Stop"),
            "/ Search",
            "q / Esc Quit",
        ]
        if key in self.profiles:
            keys = ["p Ping", "Enter Apply", *keys]
        elif key.startswith("group:") and key[6:] in self.subscriptions:
            keys = ["r Refresh", *keys]
        self.query_one("#keys", Static).update("   ".join(keys))
        if not self.table.row_count:
            self.notice(
                "No matching profiles."
                if self.filter_text
                else "No profiles. Add a subscription with the CLI."
            )

    def on_data_table_row_highlighted(self, _event):
        self.render_keys()

    def notice(self, message):
        self.query_one("#notice", Static).update(Text(message.splitlines()[0] if message else ""))

    def check_action(self, action, _parameters):
        return not isinstance(self.screen, ModalScreen) and (not self.search_open or action == "escape")

    def action_move(self, delta):
        if self.table.row_count:
            self.table.move_cursor(row=max(0, min(self.table.row_count - 1, self.table.cursor_row + delta)))

    def action_collapse(self):
        key = self.selected()
        if key.startswith("group:"):
            self.collapsed.add(key[6:])
            self.render_profiles()
        elif key in self.profiles:
            self.render_profiles("group:" + self.profiles[key].group)

    def action_expand(self):
        key = self.selected()
        if key.startswith("group:"):
            self.collapsed.discard(key[6:])
            self.render_profiles()

    def action_activate_row(self):
        key = self.selected()
        if key.startswith("group:"):
            if key[6:] in self.collapsed:
                self.action_expand()
            else:
                self.action_collapse()
        elif key in self.profiles:
            self.action_apply_profile()

    def action_add(self):
        self.push_screen(AddChoice(), self.open_add_link)

    def open_add_link(self, kind):
        if kind:
            self.push_screen(AddLink(self.paths, kind), lambda saved: self.show_added(kind, saved))

    def show_added(self, kind, identifier):
        if identifier is None:
            self.action_add()
            return
        self.filter_text = ""
        group = identifier if kind == "sub" else ""
        self.collapsed.discard(group)
        self.reload_profiles()
        if kind == "sub":
            self.render_profiles("group:" + group)
            self.refresh_subscription(group)
        else:
            self.render_profiles(identifier)
            self.notice(f"{identifier}: saved")

    def action_search(self):
        self.search_open = True
        self.search_before = self.filter_text
        field = self.query_one("#search", Input)
        field.add_class("visible")
        field.value = self.filter_text
        field.focus()

    def close_search(self):
        self.search_open = False
        self.query_one("#search", Input).remove_class("visible")
        self.table.focus()

    def action_escape(self):
        if self.search_open:
            self.filter_text = self.search_before
            self.close_search()
            self.render_profiles()
        else:
            self.exit()

    def on_input_changed(self, event: Input.Changed):
        if self.search_open:
            self.filter_text = event.value
            self.render_profiles()

    def on_input_submitted(self, _event):
        self.close_search()

    def start_job(self, operation, key, func):
        if (operation, key) in self.jobs.values():
            return
        self.jobs[self.run_worker(func, name=operation, thread=True, exit_on_error=False)] = (operation, key)

    def refresh_overview(self):
        for worker, (operation, _) in tuple(self.jobs.items()):
            if operation in {"status", "ip"}:
                del self.jobs[worker]
                worker.cancel()
        self.system_probe = None
        self.routing_name = routing.label(current_routing(self.paths))
        self.current_ip = "Checking…" if self.settings.ip_url else "—"
        self.render_overview()
        self.start_job("status", "", self.system_status)
        if self.settings.ip_url:
            self.start_job("ip", "", lambda: runtime.public_ip(self.settings.ip_url))

    def system_status(self):
        state = runtime.service_state()
        proxy = active_outbound()
        return state, proxy, runtime.timed_probe()

    def action_ping(self):
        key = self.selected()
        if key in self.profiles:
            profile = self.profiles[key]
            self.start_job("ping", key, lambda: runtime.profile_probe(self.paths, profile.config))
            self.render_profiles()

    def action_ip_check(self):
        self.push_screen(IPCheckDialog(self.paths, self.profiles.get(self.selected())))

    def action_refresh_subscription(self):
        key = self.selected()
        if not key.startswith("group:") or key[6:] not in self.subscriptions:
            return
        self.refresh_subscription(key[6:])

    def refresh_subscription(self, group):
        def refresh():
            messages = []
            sync(self.paths, group, None, report=lambda message, error=False: messages.append(message))
            return messages

        self.start_job("sync", group, refresh)
        self.render_profiles()

    def action_toggle_service(self):
        if self.applying:
            self.notice("Wait for the profile switch to finish.")
            return
        try:
            state = runtime.service_state()
            if state not in {"active", "inactive", "failed"}:
                self.notice("Wait for the sing-box service to settle.")
                return
            action = "stop" if state == "active" else "start"
            with self.suspend():
                status = runtime.privileged(action)
            if status:
                self.notice(f"Could not {action} sing-box.")
            else:
                self.notice("Service stopped." if action == "stop" else "Service started.")
        except (OSError, subprocess.SubprocessError) as error:
            self.notice(f"Service control failed: {error}")
        finally:
            self.refresh_overview()

    def action_apply_profile(self):
        key = self.selected()
        if key not in self.profiles or self.applying:
            return
        self.push_screen(
            ApplyConfirm(self.profiles[key].label), lambda confirmed: self.begin_apply(key, confirmed)
        )

    def action_choose_routing(self):
        if self.applying:
            return
        try:
            selected = routing.selected(self.paths, current_routing(self.paths))
            names = sorted(set(routing.names(self.paths)).union(selected))
            self.push_screen(
                RoutingChoice(names, selected), lambda groups: self.confirm_routing(selected, groups)
            )
        except (OSError, ValueError) as error:
            self.notice(f"Routing failed: {error}")

    def confirm_routing(self, previous, groups):
        if groups is not None:
            self.push_screen(
                ApplyConfirm(f"routing groups: {routing.label(groups)}"),
                lambda confirmed: self.apply_routing(previous, groups) if confirmed else None,
            )

    def apply_routing(self, previous, groups):
        try:
            with self.paths.lock("routing-selection"):
                if routing.selected(self.paths, current_routing(self.paths)) != previous:
                    raise ValueError("Routing selection changed. Reopen the routing menu.")
                routing.save_selection(self.paths, groups)
        except (OSError, ValueError) as error:
            self.notice(f"Routing failed: {error}")
            return
        self.applying = True
        self.notice("Checking routing groups…")
        self.start_job("routing", "", lambda: prepare_apply(self.paths, None, groups))

    def begin_apply(self, key, confirmed):
        if confirmed:
            self.applying = True
            self.notice(f"Checking {key}…")
            self.start_job("apply", key, lambda: prepare_apply(self.paths, key))

    def complete_apply(self, key, payload):
        try:
            if payload.get("unchanged"):
                finish_apply(self.paths, key, payload)
                self.notice("Already applied · HTTPS OK")
                return
            with self.suspend():
                status = finish_apply(self.paths, key, payload)
            self.notice("Applied · HTTPS OK" if status == 0 else "Apply failed or was cancelled.")
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            self.notice(f"Apply failed: {error}")
        finally:
            self.applying = False
            self.refresh_overview()

    def on_worker_state_changed(self, event: Worker.StateChanged):
        if event.worker not in self.jobs or event.state not in {WorkerState.SUCCESS, WorkerState.ERROR}:
            return
        operation, key = self.jobs.pop(event.worker)
        if event.state == WorkerState.ERROR:
            self.notice(f"{operation.capitalize()} failed: {event.worker.error}")
            if operation == "ping":
                self.probes[key] = runtime.ProbeResult("error")
            if operation == "status":
                self.service = "Unavailable"
            if operation == "ip":
                self.current_ip = "Unavailable"
            if operation in {"apply", "routing"}:
                self.applying = False
        else:
            result = event.worker.result
            if operation == "status":
                self.service, self.live_proxy, self.system_probe = result
            elif operation == "ip":
                self.current_ip = result or "Unavailable"
            elif operation == "ping":
                self.probes[key] = result
                self.notice(f"{key}: {latency(result)}" if result.ok else probe_failure(result))
            elif operation == "sync":
                self.reload_profiles()
                if result:
                    self.notice(result[-1])
            elif operation in {"apply", "routing"}:
                self.complete_apply(key if operation == "apply" else None, result)
        self.render_profiles()
        self.render_overview()


def run(paths):
    SignBoxApp(paths, Settings.load(paths)).run()
