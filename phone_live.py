"""Live Ajo groups while the app is closed: the phone looks a few times a day and says when something concerns you.

The looking is done by a small part in Android's own language, build_tools/live/LiveWatch.kt. The app hands it the list
of its live groups whenever something changes, and asks the phone to wake it every two hours when there is internet."""
import json

WATCH, JOB, HOURS = ".LiveWatch", 7407, 2


class PhoneLive:
    def __init__(self, activity, problem):
        self.activity = activity  # a function: Android can put another screen in its place
        self.problem = problem
        self.told = None

    def _name(self):
        from jnius import autoclass
        package = self.activity().getPackageName()
        return autoclass("android.content.ComponentName")(package, package + WATCH)

    def is_there(self):
        self.activity().getPackageManager().getServiceInfo(self._name(), 0)
        return True

    def hand_over(self, place, groups):
        """The list, when it is another one than before. An empty one: the phone needn't look any more."""
        words = json.dumps(groups, ensure_ascii=False, sort_keys=True)
        if words == self.told:
            return
        from jnius import autoclass, cast
        activity = self.activity()
        kept = activity.getSharedPreferences("nfh_live", 0).edit()
        kept.putString("place", place).putString("groups", words).apply()
        jobs = cast("android.app.job.JobScheduler", activity.getSystemService("jobscheduler"))
        if not groups:
            jobs.cancel(JOB)
        elif jobs.getPendingJob(JOB) is None:
            for stays in (True, False):  # stays: also after the phone was switched off and on
                try:
                    job = autoclass("android.app.job.JobInfo$Builder")(JOB, self._name())
                    job.setPeriodic(HOURS * 3600 * 1000)
                    job.setRequiredNetworkType(1)  # any internet
                    job.setPersisted(stays)
                    jobs.schedule(job.build())
                    break
                except Exception as ex:
                    self.problem(ex)
        self.told = words

    def clear(self, places):
        """The app is open: what the phone said about these groups can go."""
        from jnius import cast
        shade = cast("android.app.NotificationManager", self.activity().getSystemService("notification"))
        for at in places:
            shade.cancel(java_hash(at))


def java_hash(text):
    """The number that Android gives to a text (the notification of a group has it)."""
    n = 0
    for c in text:
        n = (31 * n + ord(c)) & 0xFFFFFFFF
    return n - (1 << 32) if n >= 1 << 31 else n


def for_this_app(activity, problem):
    """The watch, or None when this app (or this computer) has none."""
    try:
        watch = PhoneLive(activity, problem)
        return watch if watch.is_there() else None
    except Exception:
        return None
