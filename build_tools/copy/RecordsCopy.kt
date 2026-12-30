package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import android.app.backup.BackupAgent
import android.app.backup.BackupDataInput
import android.app.backup.BackupDataOutput
import android.app.backup.FullBackupDataOutput
import android.content.Context
import android.os.ParcelFileDescriptor

// The phone's own backup into its owner's Google account, at night. Android does all the work, and nfh_copy.xml says what
// goes along: only the records. This small part writes down when a copy was made, and when one came back on a new phone,
// so that the app can say so (phone_copy.py).
class RecordsCopy : BackupAgent() {

    override fun onBackup(oldState: ParcelFileDescriptor?, data: BackupDataOutput?, newState: ParcelFileDescriptor?) {}

    override fun onRestore(data: BackupDataInput?, appVersionCode: Int, newState: ParcelFileDescriptor?) {}

    override fun onFullBackup(data: FullBackupDataOutput) {
        super.onFullBackup(data)
        note("made")
    }

    override fun onQuotaExceeded(backupDataBytes: Long, quotaBytes: Long) = note("too_large")

    override fun onRestoreFinished() = note("came_back")

    private fun note(what: String) {
        getSharedPreferences("nfh_copy", Context.MODE_PRIVATE).edit().putLong(what, System.currentTimeMillis()).commit()
    }
}
