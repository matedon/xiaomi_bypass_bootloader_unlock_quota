"""macOS window placement for the launcher and worker terminals."""

import json
import shlex
import subprocess


def _run(script, *args):
    return subprocess.check_output(
        ["osascript", "-l", "JavaScript", "-e", script, "--", *args], text=True
    ).strip()


def work_area():
    # AppKit uses a bottom-left origin; Terminal and Selenium use top-left.
    return json.loads(_run('''
        ObjC.import('AppKit');
        const screen = $.NSScreen.screens.objectAtIndex(0);
        const {origin, size} = screen.visibleFrame;
        JSON.stringify([origin.x, screen.frame.size.height - origin.y - size.height,
                        size.width, size.height]);
    '''))


def open_window(argv, rect, cwd):
    command = f"cd {shlex.quote(cwd)} && exec {shlex.join(argv)}"
    return json.loads(_run('''
        function run([command, rect]) {
            const terminal = Application('Terminal');
            const tab = terminal.doScript(command);
            const tty = tab.tty();
            const win = terminal.windows().find(w => w.selectedTab().tty() === tty);
            const [x, y, width, height] = JSON.parse(rect);
            win.bounds = {x, y, width, height};
            terminal.activate();
            return JSON.stringify([win.id(), tty]);
        }
    ''', command, json.dumps(rect)))


def close_windows(windows):
    if not windows:
        return
    _run('''
        function run([windows]) {
            const terminal = Application('Terminal');
            if (!terminal.running()) return;
            let pending = JSON.parse(windows);
            // Wait for tmux clients to exit. Never close a reused window or another tab.
            for (let i = 0; i < 40 && pending.length; i++) {
                pending = pending.filter(([id, tty]) => {
                    const win = terminal.windows.byId(id);
                    if (!win.exists() || win.tabs.length !== 1) return false;
                    const tab = win.selectedTab();
                    if (tab.tty() !== tty) return false;
                    if (tab.busy()) return true;
                    win.close({saving: 'no'});
                    return false;
                });
                if (pending.length) delay(0.1);
            }
        }
    ''', json.dumps(windows))
