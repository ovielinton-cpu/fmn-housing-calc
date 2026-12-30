package {{ cookiecutter.org_name_2 }}.{{ cookiecutter.package_name }}

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.OpenableColumns
import android.widget.Toast
import java.io.File
import java.io.IOException
import kotlin.concurrent.thread

// "Open with Linton Finance Hub": WhatsApp, the phone's file list or Google Drive hands over an Excel,
// Word, PowerPoint or PDF file, or the group file of an Ajo (.ajo). This screen shows nothing. It copies the file into the app's own folder and
// brings the app to the front, which finds the file there (see open_waiting_file in main.py). The link to a live Ajo
// group (https://ovielinton-cpu.github.io/ajo/#... or lintonhub://ajo/...) goes the same way, as a file with the link in it.
class OpenFileActivity : Activity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (savedInstanceState != null) {
            finish()
            return
        }
        val uri = if (intent.action == Intent.ACTION_SEND) sentFile() else intent.data
        val type = intent.type
        val link = if (intent.action == Intent.ACTION_VIEW && (uri?.scheme == "https" || uri?.scheme == "lintonhub")) uri.toString().take(200) else null
        Toast.makeText(this, if (link == null) "Opening the file..." else "Opening the group...", Toast.LENGTH_SHORT).show()
        thread {
            val folder = File(filesDir, "office_open")
            try {
                folder.deleteRecursively()
                folder.mkdirs()
                if (link != null) {
                    val part = File(folder, "part")
                    part.writeText(link)
                    if (!part.renameTo(File(folder, "invite.live"))) throw IOException("could not keep the link")
                } else {
                    // Only files that another app really hands over: never a plain path.
                    if (uri == null || uri.scheme != "content") throw IOException("no file")
                    keep(uri, type, folder)
                }
            } catch (e: Exception) {
                try { File(folder, "failed").writeText(e.toString().take(300)) } catch (e: Exception) { }
            }
            runOnUiThread {
                packageManager.getLaunchIntentForPackage(packageName)?.let { startActivity(it) }
                finish()
            }
        }
    }

    @Suppress("DEPRECATION")
    private fun sentFile(): Uri? =
        if (Build.VERSION.SDK_INT >= 33) intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
        else intent.getParcelableExtra(Intent.EXTRA_STREAM)

    private fun keep(uri: Uri, type: String?, folder: File) {
        var name = ""
        try {
            contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
                if (it.moveToFirst() && !it.isNull(0)) name = it.getString(0)
            }
        } catch (e: Exception) { }
        name = name.substringAfterLast('/').replace(Regex("[\\\\:*?\"<>|\\p{Cntrl}]"), " ").trim().trimStart('.').takeLast(80).ifEmpty { "File" }
        if (!name.contains('.')) {
            val kind = contentResolver.getType(uri) ?: type ?: ""
            name += when {
                kind.contains("spreadsheetml") -> ".xlsx"
                kind.contains("wordprocessingml") -> ".docx"
                kind.contains("presentationml") -> ".pptx"
                kind.contains("pdf") -> ".pdf"
                kind.startsWith("text") -> ".csv"
                else -> ""  // the app looks inside
            }
        }
        val part = File(folder, "part")
        (contentResolver.openInputStream(uri) ?: throw IOException("empty")).use { from ->
            part.outputStream().use { to ->
                val piece = ByteArray(64 * 1024)
                var total = 0L
                while (true) {
                    val n = from.read(piece)
                    if (n < 0) break
                    total += n
                    if (total > 31L * 1024 * 1024) throw IOException("too big")
                    to.write(piece, 0, n)
                }
            }
        }
        if (!part.renameTo(File(folder, name))) throw IOException("could not keep the file")
    }
}
