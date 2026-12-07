package mm.companion

import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import mm.core.AppRelease
import mm.core.newestPhoneRelease
import org.json.JSONArray
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

/**
 * In-app updates (the user's choice: automatic, with a note). Looks at the GitHub releases for the newest
 * android-<version>; updating downloads its APK and hands it to Android's installer, which installs it over this one
 * (same signing key) after you tap Update there.
 */
object Updates {
    private const val API = "https://api.github.com/repos/theshayneb/media-manager-app/releases?per_page=30"
    private const val APK = "MediaManager-companion.apk"
    private const val DAY = 24L * 60 * 60 * 1000

    /** Checked at most once a day (unless [always]); null when there's nothing newer. */
    fun check(context: Context, always: Boolean = false): AppRelease? {
        val prefs = context.getSharedPreferences("updates", 0)
        val now = System.currentTimeMillis()
        if (!always && now - prefs.getLong("checked", 0) < DAY) {
            val v = prefs.getString("version", null) ?: return null
            val url = prefs.getString("url", null) ?: return null
            return newestPhoneRelease(listOf("android-$v" to url), BuildConfig.VERSION_NAME)
        }
        val list = JSONArray(String(open(API).inputStream.use { it.readBytes() }))
        val releases = (0 until list.length()).map { i ->
            val r = list.getJSONObject(i)
            val assets = r.optJSONArray("assets") ?: JSONArray()
            val apk = (0 until assets.length()).map { assets.getJSONObject(it) }
                .firstOrNull { it.optString("name") == APK }?.optString("browser_download_url")
            r.optString("tag_name") to (if (r.optBoolean("draft")) null else apk)
        }
        val found = newestPhoneRelease(releases, BuildConfig.VERSION_NAME)
        prefs.edit().putLong("checked", now).putString("version", found?.version).putString("url", found?.url).apply()
        return found
    }

    /** Downloads the APK into the app's cache; [progress] gets 0..1. */
    fun download(context: Context, release: AppRelease, progress: (Float) -> Unit): File {
        val dir = File(context.cacheDir, "updates").apply { deleteRecursively(); mkdirs() }
        val file = File(dir, APK)
        val conn = open(release.url)
        val total = conn.contentLengthLong
        conn.inputStream.use { input ->
            file.outputStream().use { out ->
                val buf = ByteArray(1 shl 16)
                var done = 0L
                while (true) {
                    val n = input.read(buf)
                    if (n < 0) break
                    out.write(buf, 0, n)
                    done += n
                    if (total > 0) progress(done.toFloat() / total)
                }
            }
        }
        if (file.length() < 100_000) throw java.io.IOException("The download is too small to be the app")
        return file
    }

    /** Opens Android's installer on the downloaded APK. */
    fun install(context: Context, apk: File) {
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.updates", apk)
        context.startActivity(Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        })
    }

    private fun open(url: String): HttpURLConnection {
        val conn = URL(url).openConnection() as HttpURLConnection
        conn.setRequestProperty("User-Agent", "app-updater/1.0")
        conn.setRequestProperty("Accept", "application/vnd.github+json")
        conn.connectTimeout = 20_000
        conn.readTimeout = 60_000
        conn.instanceFollowRedirects = true  // GitHub's download links redirect (https → https)
        if (conn.responseCode !in 200..299) throw java.io.IOException("GitHub answered ${conn.responseCode}")
        return conn
    }
}
