"""Replay a recorded sequence saved as `sequence.json`.

Usage: run this script after a recorder saved `sequence.json`.
It will load the file and replay the recorded events.
Requires: pynput
"""
import time
import json
import threading
from pynput import mouse, keyboard
from input_sequence_loader import load_sequence
import ctypes
def _get_virtual_bounds():
	SM_XVIRTUALSCREEN = 76
	SM_YVIRTUALSCREEN = 77
	SM_CXVIRTUALSCREEN = 78
	SM_CYVIRTUALSCREEN = 79
	user32 = ctypes.windll.user32
	left = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
	top = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
	width = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
	height = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
	return left, top, width, height

def _clamp_to_virtual(x, y):
	left, top, width, height = _get_virtual_bounds()
	min_x = left
	min_y = top
	max_x = left + width - 1
	max_y = top + height - 1
	if x < min_x:
		x = min_x
	elif x > max_x:
		x = max_x
	if y < min_y:
		y = min_y
	elif y > max_y:
		y = max_y
	return int(x), int(y)

mouse_ctl = mouse.Controller()
kbd_ctl = keyboard.Controller()

def parse_key(kstr):
	if kstr is None:
		return None
	if isinstance(kstr, str) and kstr.startswith("Key."):
		name = kstr.split(".",1)[1]
		return getattr(keyboard.Key, name)
	if isinstance(kstr, str) and len(kstr) == 1:
		return keyboard.KeyCode.from_char(kstr)
	return None

def do_event(ev):
	t = ev.get("type")
	if t == "move":
		cx, cy = _clamp_to_virtual(ev["x"], ev["y"])
		mouse_ctl.position = (cx, cy)
	elif t == "click":
		btn = getattr(mouse.Button, ev["button"].split(".")[1])
		if ev["pressed"]:
			mouse_ctl.press(btn)
		else:
			mouse_ctl.release(btn)
	elif t == "scroll":
		mouse_ctl.scroll(ev["dx"], ev["dy"])
	elif t == "key_press":
		k = parse_key(ev.get("key"))
		if k:
			kbd_ctl.press(k)
	elif t == "key_release":
		k = parse_key(ev.get("key"))
		if k:
			kbd_ctl.release(k)

def replay_from_events(events, delay=0, stop_event=None):
	"""Replay a list of event dicts (as returned by `load_sequence`)."""
	if delay:
		time.sleep(delay)
	last_t = 0.0
	for ev in events:
		if stop_event is not None and stop_event.is_set():
			return False
		dt = ev.get("t", 0) - last_t
		if dt > 0:
			time.sleep(dt)
		do_event(ev)
		last_t = ev.get("t", last_t)
	return True

def replay_from_string(json_text, delay=0):
	events = json.loads(json_text)
	replay_from_events(events, delay=delay)

def replay_from_file(path="sequence.json", delay=3):
	# Set DPI awareness for accurate cursor positions
	try:
		ctypes.windll.user32.SetProcessDPIAware()
	except Exception:
		pass
	data = load_sequence(path)
	initial_pos = data.get("initial_pos")
	initial_title = data.get("initial_window_title") or ""
	events = data.get("events", [])

	# Move and click an anchor point to ensure the target window has focus
	try:
		ax, ay = _clamp_to_virtual(600, 300)
		mouse_ctl.position = (ax, ay)
		mouse_ctl.click(mouse.Button.left, 1)
	except Exception:
		pass

	# Move to recorded initial position if available
	if initial_pos:
		try:
			cx, cy = _clamp_to_virtual(int(initial_pos[0]), int(initial_pos[1]))
			mouse_ctl.position = (cx, cy)
		except Exception:
			pass

	# Start ESC listener to allow stopping replay
	def _start_esc_listener(stop_evt):
		def _on_press(key):
			try:
				if key == keyboard.Key.esc:
					stop_evt.set()
			except Exception:
				pass
		listener = keyboard.Listener(on_press=_on_press)
		listener.start()
		return listener

	# Replay events; after each run show dialog asking to repeat or cancel
	try:
		import tkinter as tk
	except Exception:
		tk = None

	keep_running = True
	while keep_running:
		stop_evt = threading.Event()
		listener = None
		try:
			listener = _start_esc_listener(stop_evt)
		except Exception:
			listener = None

		completed = replay_from_events(events, delay=delay, stop_event=stop_evt)

		# Stop the ESC listener if it was started
		try:
			if listener is not None:
				listener.stop()
		except Exception:
			pass

		# Show a modal dialog offering repeat or cancel
		if tk is None:
			# Fallback: show MessageBox if Tkinter unavailable
			try:
				ctypes.windll.user32.MessageBoxW(0, "Playback finished", "Input Recorder", 0)
			except Exception:
				pass
			break

		# Build the Tk dialog UI
		try:
			root = tk.Tk()
			root.withdraw()

			dlg = tk.Toplevel(root)
			dlg.title("Input Recorder")
			dlg.resizable(False, False)
			lbl = tk.Label(dlg, text="Playback finished", padx=30, pady=20, font=("Segoe UI", 14))
			lbl.pack()
			result = {"repeat": False}

			def do_repeat():
				result["repeat"] = True
				dlg.destroy()

			def do_cancel():
				dlg.destroy()

			btn_frame = tk.Frame(dlg)
			btn_frame.pack(pady=10)

			def create_rounded_button(parent, text, cmd, width_px=220, height_px=36, bg="#cfe9ff", activebg="#9fd6ff", fg="#000"):
				frame = tk.Frame(parent, bg=parent.cget("bg"))
				can = tk.Canvas(frame, width=width_px, height=height_px, highlightthickness=0, bg=parent.cget("bg"))
				r = 10
				can.create_arc((0, 0, r*2, r*2), start=90, extent=90, fill=bg, outline=bg, tags=("shape",))
				can.create_arc((width_px-r*2, 0, width_px, r*2), start=0, extent=90, fill=bg, outline=bg, tags=("shape",))
				can.create_arc((0, height_px-r*2, r*2, height_px), start=180, extent=90, fill=bg, outline=bg, tags=("shape",))
				can.create_arc((width_px-r*2, height_px-r*2, width_px, height_px), start=270, extent=90, fill=bg, outline=bg, tags=("shape",))
				can.create_rectangle((r, 0, width_px-r, height_px), fill=bg, outline=bg, tags=("shape",))
				can.create_rectangle((0, r, width_px, height_px-r), fill=bg, outline=bg, tags=("shape",))
				tid = can.create_text(width_px//2, height_px//2, text=text, fill=fg, font=("Segoe UI", 11))
				can.pack()

				def on_enter(e):
					can.config(cursor="hand2")

				def on_press(e):
					can.itemconfig("shape", fill=activebg, outline=activebg)

				def on_release(e):
					can.itemconfig("shape", fill=bg, outline=bg)
					try:
						cmd()
					except Exception:
						pass

				can.bind("<Enter>", on_enter)
				can.bind("<ButtonPress-1>", on_press)
				can.bind("<ButtonRelease-1>", on_release)
				return frame

			left_btn = create_rounded_button(btn_frame, "Repeat playback", do_repeat, width_px=260, height_px=34, bg="#4a90e2", activebg="#2f6fb3")
			left_btn.pack(side="left", padx=8)
			right_btn = create_rounded_button(btn_frame, "Cancel", do_cancel, width_px=140, height_px=34, bg=dlg.cget("bg"), activebg=dlg.cget("bg"))
			right_btn.pack(side="left", padx=8)

			dlg.protocol("WM_DELETE_WINDOW", do_cancel)
			dlg.update_idletasks()
			# Add 100px to dialog width for spacing
			new_w = dlg.winfo_reqwidth() + 100
			new_h = dlg.winfo_reqheight()
			x = (dlg.winfo_screenwidth() - new_w) // 2
			y = (dlg.winfo_screenheight() - new_h) // 2
			dlg.geometry(f"{new_w}x{new_h}+{x}+{y}")
			root.deiconify()
			root.withdraw()
			root.wait_window(dlg)
			root.destroy()

			if result.get("repeat"):
				# Repeat playback after a short delay
				keep_running = True
				delay = 1
				continue
			else:
				break
		except Exception:
			# Exit loop if dialog creation fails
			break


if __name__ == "__main__":
	replay_from_file("sequence.json", delay=3)
