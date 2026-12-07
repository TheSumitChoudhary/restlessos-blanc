"""Entry point inside the offline installer bundle."""
from pathlib import Path
import os
import shutil
import sys
import tempfile
import threading
import webbrowser
import zipfile

from engine import Installer, Phone, Stop, UNLOCK_URL


class Bundle:
    public = False

    def __init__(self, archive, root):
        self.archive, self.root = archive, root
        with zipfile.ZipFile(archive) as app:
            self.public = "public_payload.py" in app.namelist()
            for name in app.namelist():
                if name.startswith(("tools/", "baseline/")) or name == "check_phone.py":
                    path = Path(app.extract(name, root))
                    if name.startswith("tools/"):
                        path.chmod(0o700)
        if self.public:
            from public_payload import PublicPayload
            self.payload = PublicPayload(archive, root, root.parent)

    def images(self):
        if self.public:
            return self.payload.images()
        folder = self.root / "images"
        with zipfile.ZipFile(self.archive) as app:
            names = [entry for entry in app.infolist() if entry.filename.startswith("images/")]
            needed = sum(f.file_size for f in names if not (self.root / f.filename).exists())
            if shutil.disk_usage(self.root).free < needed + 32 * 1024**2:
                raise Stop("Free at least 2.1 GB on the computer to prepare the images.")
            for entry in names:
                target = self.root / entry.filename
                if not target.exists():
                    folder.mkdir(exist_ok=True)
                    partial = target.with_suffix(".part")
                    with app.open(entry) as source, partial.open("wb") as dest:
                        shutil.copyfileobj(source, dest, 1024**2)
                    partial.replace(target)
        return folder


def gui(engine, bundle):
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk, GLib, Gtk

    class App(Gtk.Application):
        def __init__(self):
            super().__init__(application_id="app.restlessos.BlancInstaller")
            self.window = None
            self.busy = False
            self.phone = None

        def do_activate(self):
            if self.window:
                self.window.present()
                return
            self.window = Gtk.ApplicationWindow(application=self, title="RestlessOS Installer")
            self.window.set_default_size(550, 395)
            self.window.set_icon_name("app.restlessos.BlancInstaller")
            self.window.connect("close-request", lambda *_: self.busy)
            css = Gtk.CssProvider()
            css.load_from_string("""
                .panel { padding: 28px; } .banner { background: #172f24; color: #f1f6e9; padding: 22px 25px; }
                .brand { font-size: 29px; font-weight: bold; } .model { color: #d2e6bd; }
                .headline { font-size: 21px; font-weight: bold; }
                .suggested-action { background: #365e43; color: white; }
            """)
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            header = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            header.add_css_class("banner")
            for value, style in [("RestlessOS Installer", "brand"), ("Motorola Razr Fold   /   XT2651-2   /   Android 17", "model")]:
                label = Gtk.Label(label=value, xalign=0)
                label.add_css_class(style)
                header.append(label)
            body.append(header)
            panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=13)
            panel.add_css_class("panel")
            body.append(panel)
            self.title = Gtk.Label(xalign=0, wrap=True)
            self.title.add_css_class("headline")
            self.description = Gtk.Label(xalign=0, wrap=True, selectable=True)
            self.description.set_max_width_chars(58)
            self.progress = Gtk.Spinner(halign=Gtk.Align.START)
            for widget in (self.title, self.description, self.progress):
                panel.append(widget)
            actions = Gtk.Box(spacing=12)
            self.action = Gtk.Button()
            self.action.add_css_class("suggested-action")
            self.action.connect("clicked", self.next_action)
            self.scan_button = Gtk.Button(label="Check again")
            self.scan_button.connect("clicked", lambda *_: self.scan())
            actions.append(self.action)
            actions.append(self.scan_button)
            if bundle.public:
                self.prepare = Gtk.Button(label="Prepare firmware…")
                self.prepare.connect("clicked", self.choose_firmware)
                actions.append(self.prepare)
            panel.append(actions)
            if bundle.public:
                self.prep_note = Gtk.Label(xalign=0, wrap=True, max_width_chars=58)
                panel.append(self.prep_note)
            self.window.set_child(body)
            self.window.present()
            engine.report = lambda message: GLib.idle_add(self.show_progress, "Installing RestlessOS", message)
            self.scan()
            GLib.timeout_add_seconds(4, self.watch_for_phone)

        def show_progress(self, title, detail):
            self.title.set_text(title)
            self.description.set_text(detail)
            return False

        def work(self, title, detail, fn, quiet=False):
            if self.busy:
                return
            self.busy = True
            self.action.set_visible(False)
            self.scan_button.set_sensitive(False)
            if bundle.public:
                self.prepare.set_sensitive(False)
            if not quiet:
                self.progress.set_visible(True)
                self.progress.start()
                self.show_progress(title, detail)

            def run():
                try:
                    value = fn()
                except Exception as e:
                    value = Phone("error", "Action stopped", str(e))
                GLib.idle_add(self.done, value)
            threading.Thread(target=run, daemon=True).start()

        def done(self, phone):
            self.busy = False
            self.progress.stop()
            self.progress.set_visible(False)
            self.scan_button.set_sensitive(True)
            if bundle.public:
                ready = bundle.payload.ready()
                self.prepare.set_sensitive(True)
                self.prep_note.set_text("Firmware prepared on this computer." if ready else
                    "For a clean install, select the RETUS W3WBS36.36-123-2-1 firmware ZIP. Preparation downloads 1.14 GB of RestlessOS and needs 18 GiB free. You can check a connected phone first.")
            self.phone = phone
            self.show_progress(phone.title, phone.detail)
            labels = {"ready": "Review installation…", "resume": "Review interrupted install…", "locked": "Motorola unlock guide ↗"}
            self.action.set_visible(phone.state in labels and
                                    (not bundle.public or phone.state == "locked" or ready))
            self.action.set_label(labels.get(phone.state, ""))
            return False

        def scan(self):
            self.work("Checking your phone…", "Looking for a USB-connected Razr Fold.", engine.scan)

        def watch_for_phone(self):
            if self.phone and self.phone.state == "waiting" and not self.busy:
                self.work("", "", engine.scan, quiet=True)
            return True

        def choose_firmware(self, *_):
            chooser = Gtk.FileChooserNative.new("Select the original Motorola firmware ZIP", self.window,
                                                Gtk.FileChooserAction.OPEN, "Prepare firmware", "Cancel")
            self.chooser = chooser
            only_zip = Gtk.FileFilter()
            only_zip.set_name("Motorola firmware ZIP")
            only_zip.add_pattern("*.zip")
            chooser.add_filter(only_zip)

            def selected(dialog, response):
                file = dialog.get_file() if response == Gtk.ResponseType.ACCEPT else None
                dialog.destroy()
                self.chooser = None
                if file and file.get_path():
                    def prepare():
                        def progress(message):
                            GLib.idle_add(self.show_progress, "Preparing firmware", message)
                        bundle.payload.prepare(Path(file.get_path()), progress)
                        return engine.scan()
                    self.work("Preparing firmware", "Checking the selected file…", prepare)
            chooser.connect("response", selected)
            chooser.show()

        def next_action(self, *_):
            target = self.phone
            if target.state == "locked":
                webbrowser.open(UNLOCK_URL)
                return
            if target.state not in {"ready", "resume"}:
                return
            dialog = Gtk.Dialog(title="Review clean installation", transient_for=self.window, modal=True)
            dialog.set_default_size(470, -1)
            dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
            install = dialog.add_button("Erase phone and install", Gtk.ResponseType.ACCEPT)
            install.add_css_class("destructive-action")
            install.set_sensitive(False)
            dialog.set_default_response(Gtk.ResponseType.CANCEL)
            box = dialog.get_content_area()
            box.add_css_class("panel")
            box.set_spacing(14)
            title = Gtk.Label(label="Install RestlessOS on this Razr Fold?", xalign=0, wrap=True)
            title.add_css_class("headline")
            box.append(title)
            message = (f"XT2651-2 · active slot {target.slot.upper()}\n\nThis clean installation writes the system and boot files, "
                       "changes verified-boot metadata, and factory-resets the phone. Apps, accounts, settings and files in "
                       "internal storage will be erased. Keep the phone connected while the installer works.")
            box.append(Gtk.Label(label=message, xalign=0, wrap=True, max_width_chars=48))
            confirm = Gtk.CheckButton(label="I have backed up my data and want to erase this phone.")
            confirm.connect("toggled", lambda button: install.set_sensitive(button.get_active()))
            box.append(confirm)

            def reply(dlg, response):
                approved = response == Gtk.ResponseType.ACCEPT and confirm.get_active()
                dlg.destroy()
                if approved:
                    def execute():
                        engine.install(target, bundle.images)
                        return Phone("waiting", "Image written · finish Android setup",
                                     "Complete setup on the Razr, re-enable USB debugging and authorize this computer. Then choose Check again to verify the booted phone.")
                    self.work("Preparing installation…", "Checking the selected phone again.", execute)
            dialog.connect("response", reply)
            dialog.present()

    return App().run([sys.argv[0]])


def main():
    if sys.argv[1:] in (["--help"], ["-h"]):
        print("RestlessOS Installer for Motorola XT2651-2\n"
              "Run without arguments to open the graphical installer.\n"
              "--check                    Check a connected phone (read-only).\n"
              "--prepare MOTOROLA.zip     Prepare firmware for the public edition.\n"
              "--verify-package           Verify the four installation images.")
        return 0
    os.umask(0o077)
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "restlessos-blanc"
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "restlessos-blanc"
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        root = Path(temp)
        bundle = Bundle(Path(sys.argv[0]).resolve(), root)
        engine = Installer(root, state, print)
        if bundle.public and len(sys.argv) == 3 and sys.argv[1] == "--prepare":
            bundle.payload.prepare(Path(sys.argv[2]), lambda message: print(message, flush=True))
            print("Verified firmware is ready.")
            return 0
        if sys.argv[1:] == ["--check"]:
            result = engine.scan()
            print(result.title + "\n" + result.detail)
            return 0 if result.state == "installed" else 1
        if sys.argv[1:] == ["--verify-package"]:
            from engine import BOOT_FILES, sha256
            images = bundle.images()
            for name, digest in {"system.img": engine.release["image_sha256"], **BOOT_FILES}.items():
                if sha256(images / name) != digest:
                    raise Stop("Invalid image: " + name)
                print("Verified " + name)
            return 0
        if sys.argv[1:] not in ([], ["restlessos-installer:open"]):
            raise Stop("Open the launcher without arguments, or use --check for a read-only handset check.")
        return gui(engine, bundle)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Stop, OSError, ValueError, zipfile.BadZipFile, ImportError) as error:
        sys.exit(str(error))
