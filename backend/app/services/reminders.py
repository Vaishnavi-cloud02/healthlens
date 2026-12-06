import os
import subprocess
import sys
import threading
import time
from datetime import datetime

from app.database import Session, database_ready
from app.models import DailyCheckin, NotificationSetting, ReminderDispatch, UserProfile
from app.services.activity import local_now, reminder_is_due

_MESSAGE = "Your HealthLens daily check-in is ready. Complete your food and water log to view today's summary."


def start_reminders(app):
    thread = threading.Thread(target=_loop, args=(app,), name="healthlens-reminders", daemon=True)
    thread.start()


def _loop(app):
    while True:
        try:
            with app.app_context():
                if database_ready():
                    dispatch_due_reminders()
        except Exception:
            app.logger.exception("The reminder check failed.")
        time.sleep(30)


def dispatch_due_reminders(show=None):
    if show is None:
        show = _show_windows_toast
    settings = Session.query(NotificationSetting).filter_by(enabled=True).all()
    for setting in settings:
        profile = Session.query(UserProfile).filter_by(user_id=setting.user_id).one_or_none()
        moment = local_now(profile.time_zone if profile else "")
        today = moment.date()
        now_minutes = moment.hour * 60 + moment.minute
        if not reminder_is_due(now_minutes, setting.notify_time, setting.quiet_start, setting.quiet_end):
            continue
        already = (
            Session.query(ReminderDispatch).filter_by(user_id=setting.user_id, sent_on=today).one_or_none()
        )
        if already is not None:
            continue
        checkin = Session.query(DailyCheckin).filter_by(user_id=setting.user_id, log_date=today).one_or_none()
        if checkin is not None:
            continue
        if not show(_MESSAGE):
            continue
        Session.add(ReminderDispatch(user_id=setting.user_id, sent_on=today, created_at=datetime.now()))
        Session.commit()


def _show_windows_toast(body):
    if sys.platform != "win32":
        return False
    script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$icon = New-Object System.Windows.Forms.NotifyIcon; "
        "$icon.Icon = [System.Drawing.SystemIcons]::Information; "
        "$icon.Visible = $true; "
        "$icon.BalloonTipTitle = 'HealthLens'; "
        "$icon.BalloonTipText = $env:HEALTHLENS_REMINDER; "
        "$icon.ShowBalloonTip(12000); "
        "Start-Sleep -Seconds 12; "
        "$icon.Dispose()"
    )
    env = os.environ.copy()
    env["HEALTHLENS_REMINDER"] = body
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError:
        return False
    return True
