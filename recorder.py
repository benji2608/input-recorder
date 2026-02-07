"""
Input recorder: captures mouse and keyboard events to a JSON file.

Run as script to record `sequence.json` in the same folder. GUI popups
are used to control playback and indicate recording state.
"""
import time
import json
import threading
import ctypes

try:
	from pynput import mouse, keyboard
except Exception as e:
	raise ImportError("pynput is required. Install with 'pip install pynput' and retry") from e


def show_recording_indicator():
	"""Create a small topmost window showing a red recording indicator.

	Returns the Tk root window object or None if Tk isn't available.
	"""
	try:
		import tkinter as tk
	except Exception:
		return None
	try:
		root = tk.Tk()
		root.overrideredirect(True)
		root.attributes("-topmost", True)
		root.config(bg="#222222")
		try:
			root.deiconify()
			root.lift()
			root.attributes("-alpha", 0.95)
		except Exception:
			pass
		frame = tk.Frame(root, bg="#222222")
		frame.pack(padx=8, pady=6)
		dot = tk.Label(frame, text="●", fg="#ff3333", bg="#222222", font=("Segoe UI", 14, "bold"))
		dot.pack(side="left", padx=(0,6))
		lbl = tk.Label(frame, text="Recording", fg="#ffffff", bg="#222222", font=("Segoe UI", 14))
		lbl.pack(side="left")
		root.update_idletasks()
		w = root.winfo_reqwidth()
		h = root.winfo_reqheight()
		margin = 10
		x = root.winfo_screenwidth() - w - margin
		y = margin
		root.geometry(f"{w}x{h}+{x}+{y}")
		return root
	except Exception:
		return None


def get_active_window_title():
	"""Return the title of the currently active window, or empty string.

	Uses Windows API; returns empty string on failure.
	"""
	try:
		buf = ctypes.create_unicode_buffer(1024)
		hwnd = ctypes.windll.user32.GetForegroundWindow()
		if hwnd:
			ctypes.windll.user32.GetWindowTextW(hwnd, buf, 1024)
			return buf.value
	except Exception:
		pass
	return ""


def _get_virtual_bounds():
	"""Return virtual screen bounds (left, top, width, height)."""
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
	"""Clamp coordinates to the virtual screen bounds and return integers."""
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


events = []
start_time = None


def now():
	"""Return elapsed time (seconds) since recording started, rounded."""
	return round(time.time() - start_time, 4)


def on_move(x, y):
	# record mouse movement event
	events.append({"t": now(), "type": "move", "x": x, "y": y})


def on_click(x, y, button, pressed):
	# record mouse click/press/release events
	events.append({"t": now(), "type": "click", "x": x, "y": y,
				   "button": str(button), "pressed": pressed})


def on_scroll(x, y, dx, dy):
	# record scroll events
	events.append({"t": now(), "type": "scroll", "x": x, "y": y, "dx": dx, "dy": dy})


def on_press(key):
	# record key press (character or special key)
	try:
		k = key.char
	except AttributeError:
		k = str(key)
	events.append({"t": now(), "type": "key_press", "key": k})


def on_release(key):
	# record key release
	try:
		k = key.char
	except AttributeError:
		k = str(key)
	events.append({"t": now(), "type": "key_release", "key": k})


def record(seconds=20, outpath="sequence.json"):
	"""Record mouse and keyboard events for `seconds` and save to `outpath`.

	Shows a small indicator during recording and a post-record dialog to
	optionally play the saved sequence.
	"""
	global start_time
	start_time = time.time()
	try:
		ctypes.windll.user32.SetProcessDPIAware()
	except Exception:
		pass
	mouse_ctl = mouse.Controller()
	ax, ay = _clamp_to_virtual(600, 300)
	try:
		mouse_ctl.position = (ax, ay)
	except Exception:
		pass
	initial_pos = tuple(mouse_ctl.position)
	initial_title = get_active_window_title()
	stop_event = threading.Event()

	def on_press_wrapped(key):
		try:
			k = key.char
		except AttributeError:
			k = str(key)
		events.append({"t": now(), "type": "key_press", "key": k})
		if key == keyboard.Key.esc:
			stop_event.set()
			return False

	# start listeners to capture mouse and keyboard
	m = mouse.Listener(on_move=on_move, on_click=on_click, on_scroll=on_scroll)
	k = keyboard.Listener(on_press=on_press_wrapped, on_release=on_release)
	indicator = show_recording_indicator()
	m.start()
	k.start()
	end_time = time.time() + seconds
	while time.time() < end_time and not stop_event.is_set():
		time.sleep(0.05)
		if indicator is not None:
			try:
				indicator.update()
			except Exception:
				pass
	try:
		k.stop()
	except Exception:
		pass
	try:
		m.stop()
	except Exception:
		pass
	out = {
		"initial_pos": [int(initial_pos[0]), int(initial_pos[1])],
		"initial_window_title": initial_title,
		"events": events,
	}
	with open(outpath, "w", encoding="utf-8") as f:
		json.dump(out, f, indent=2, ensure_ascii=False)

	try:
		import tkinter as tk

		def ask_playback():
			root = tk.Tk()
			root.withdraw()
			try:
				if indicator is not None:
					indicator.destroy()
			except Exception:
				pass
			dlg = tk.Toplevel(root)
			dlg.title("Input Recorder")
			dlg.resizable(False, False)
			lbl = tk.Label(dlg, text="Recording finished", padx=30, pady=20, font=("Segoe UI", 14))
			lbl.pack()
			result = {"play": False}

			def do_play():
				result["play"] = True
				dlg.destroy()

			def do_cancel():
				dlg.destroy()

			btn_frame = tk.Frame(dlg)
			btn_frame.pack(pady=10)

			def create_rounded_button(parent, text, cmd, width_px=260, height_px=34, bg="#4a90e2", activebg="#2f6fb3", fg="#000"):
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

			left_btn = create_rounded_button(btn_frame, "Play recording", do_play)
			left_btn.pack(side="left", padx=8)
			right_btn = create_rounded_button(btn_frame, "Cancel", do_cancel, width_px=140, height_px=34, bg=dlg.cget("bg"), activebg=dlg.cget("bg"))
			right_btn.pack(side="left", padx=8)

			dlg.protocol("WM_DELETE_WINDOW", do_cancel)
			dlg.update_idletasks()
			new_w = dlg.winfo_reqwidth() + 100
			new_h = dlg.winfo_reqheight()
			x = (dlg.winfo_screenwidth() - new_w) // 2
			y = (dlg.winfo_screenheight() - new_h) // 2
			dlg.geometry(f"{new_w}x{new_h}+{x}+{y}")
			root.deiconify()
			root.withdraw()
			root.wait_window(dlg)
			root.destroy()
			return result["play"]

		play = ask_playback()
	except Exception:
		try:
			if indicator is not None:
				indicator.destroy()
		except Exception:
			pass
		ctypes.windll.user32.MessageBoxW(0, "Recording finished", "Input Recorder", 0)
		play = False

	if play:
		try:
			mouse_click_ctl = mouse.Controller()
			try:
				mouse_click_ctl.click(mouse.Button.left, 1)
			except Exception:
				pass
			import replay
			replay.replay_from_file(outpath, delay=1)
		except Exception:
			pass

	try:
		if indicator is not None:
			indicator.destroy()
	except Exception:
		pass

	return out


if __name__ == "__main__":
	print("Recording for 20 seconds...")
	print('Press "Esc" to stop recording')
	record(20)
