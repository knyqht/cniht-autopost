package app.cniht;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;

/** The look in the background. Android allows one every 15 minutes at most, and makes it rarer when the phone sleeps. */
public final class Check extends JobService {
    private static final int ID = 1;

    static void plan(Context context) {
        JobScheduler s = context.getSystemService(JobScheduler.class);
        if (s.getPendingJob(ID) == null) s.schedule(new JobInfo.Builder(ID, new ComponentName(context, Check.class)).setPeriodic(Rules.HOUR / 4).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true).build());
    }

    @Override
    public boolean onStartJob(JobParameters job) {
        new Thread(() -> {
            Sync.look(this, true);
            jobFinished(job, false);
        }, "check").start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters job) {
        return false; // the next one comes in any case
    }
}
