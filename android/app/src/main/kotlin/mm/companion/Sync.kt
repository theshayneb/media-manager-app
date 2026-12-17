package mm.companion

import android.content.Context
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import mm.core.Adjustments
import mm.core.Change
import mm.core.DEFAULT_RENAME_PATTERN
import mm.core.DEFAULT_TEMPLATES
import mm.core.FilenameTemplate
import mm.core.Png
import mm.core.Turn
import mm.core.applyTags
import mm.core.formatPattern
import org.json.JSONObject
import java.io.File
import java.time.LocalDateTime
import java.util.concurrent.TimeUnit

/** What the Windows app shares through OneDrive (companion.json), kept on the phone for when it's offline. */
class Shared(private val context: Context) {
    private val file = File(context.filesDir, "companion.json")
    private val json: JSONObject = runCatching { JSONObject(file.readText()) }.getOrDefault(JSONObject())

    fun save(text: String) { JSONObject(text); file.writeText(text) }

    /** The PC's sets (companion.json), with the phone's own changes the PC doesn't have yet on top. */
    val keywordSets: LinkedHashMap<String, List<String>>
        get() {
            val out = LinkedHashMap<String, List<String>>()
            json.optJSONObject("keyword_sets")?.let { sets ->
                for (k in sets.keys()) { val a = sets.getJSONArray(k); out[k] = (0 until a.length()).map { a.getString(it) } }
            }
            return PhoneSets(context).applyTo(out, phoneApplied)
        }

    /** The PC's saved places (a JSON list) and when they last changed there (ms). */
    val placesJson: String? get() = json.optJSONArray("location_places")?.toString()
    val placesChanged: Long get() = json.optLong("places_changed", 0)

    /** The phone's set changes the PC has done (their time, ms). */
    val phoneApplied: Long get() = json.optLong("phone_applied", 0)
    val currentSet: String get() = json.optString("current_keyword_set", "")
    val renamePattern: String get() = json.optString("rename_pattern", DEFAULT_RENAME_PATTERN).ifBlank { DEFAULT_RENAME_PATTERN }
    val templates: List<FilenameTemplate>
        get() {
            val arr = json.optJSONArray("templates") ?: return DEFAULT_TEMPLATES
            return (0 until arr.length()).map { arr.getJSONObject(it) }
                .map { FilenameTemplate(it.optString("name"), it.optString("pattern"), it.optBoolean("utc")) }
                .ifEmpty { DEFAULT_TEMPLATES }
        }
    val lastEdit: Map<String, Int>
        get() = json.optJSONObject("last_edit")?.let { o -> o.keys().asSequence().associateWith { o.optInt(it) } } ?: emptyMap()
}

object Sync {
    /** One sync at a time: the "now" one and the hourly one used to run together and change the same
     *  OneDrive file at once (OneDrive then refuses one: 409 "resourceModified"). */
    val running = kotlinx.coroutines.sync.Mutex()

    private const val ONCE = "sync-now"
    private const val HOURLY = "sync-hourly"

    /** Stop a sync that's running or about to (Clear the list). The hourly one carries on. */
    fun stop(context: Context) {
        WorkManager.getInstance(context).cancelUniqueWork(ONCE)
    }

    fun schedule(context: Context) {
        // Settings › "Wi-Fi only": then only on a network that isn't metered.
        val wifiOnly = context.getSharedPreferences("onedrive", Context.MODE_PRIVATE).getBoolean("wifi_only", false)
        val online = Constraints.Builder()
            .setRequiredNetworkType(if (wifiOnly) NetworkType.UNMETERED else NetworkType.CONNECTED).build()
        val wm = WorkManager.getInstance(context)
        wm.enqueueUniqueWork(ONCE, ExistingWorkPolicy.REPLACE,
            OneTimeWorkRequestBuilder<SyncWorker>().setConstraints(online).build())
        wm.enqueueUniquePeriodicWork(HOURLY, ExistingPeriodicWorkPolicy.UPDATE,
            PeriodicWorkRequestBuilder<SyncWorker>(1, TimeUnit.HOURS).setConstraints(online).build())
    }
}

/** Does the queued changes to the OneDrive copies (in order; a photo not uploaded yet waits). */
class SyncWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result = Sync.running.withLock { sync() }

    private suspend fun sync(): Result = withContext(Dispatchers.IO) {
        val drive = OneDrive(applicationContext)
        if (!drive.signedIn) return@withContext Result.success()
        runCatching { drive.companion()?.let { Shared(applicationContext).save(it) } }
        runCatching {  // keyword sets made or changed here, for the PC
            val sets = PhoneSets(applicationContext)
            sets.forgetUpTo(Shared(applicationContext).phoneApplied)
            sets.exchange(drive, Shared(applicationContext).phoneApplied)  // merged with OneDrive's: nothing lost
        }
        runCatching {  // saved places: the PC's if newer; the phone's to OneDrive
            PhonePlaces.adopt(applicationContext, Shared(applicationContext))
            PhonePlaces.toJson(applicationContext)?.let { drive.writeText(PhonePlaces.FILE, it) }
        }
        runCatching { drive.writeText(PhoneBackup.FILE, PhoneBackup.toJson(applicationContext)) }  // the settings' copy
        val queue = SyncQueue(applicationContext)
        val shared = Shared(applicationContext)
        val ids = applicationContext.getSharedPreferences("onedrive-items", Context.MODE_PRIVATE)
        var waiting = false
        for ((photoId, entries) in queue.all().groupBy { it.photoId }) {
            try {
                val first = entries.first()
                val taken = runCatching { LocalDateTime.parse(first.taken, EXIF_DATE) }.getOrNull()
                var item = ids.getString(photoId.toString(), null)?.let { drive.itemById(it) }
                if (item == null) {
                    val patternName = taken?.let { formatPattern(shared.renamePattern, it) + "." + first.name.substringAfterLast('.', "jpg") }
                    item = drive.find(listOf(first.name, first.originalName), taken, listOfNotNull(patternName))
                }
                if (item == null && entries.any { it.change == Change.Delete }) {
                    // Deleted on the phone and not in OneDrive (never uploaded, or deleted there already): done.
                    queue.remove(entries.map { it.id }.toSet())
                    continue
                }
                if (item == null) {
                    queue.setError(entries.map { it.id }.toSet(), "Not in OneDrive yet (waiting for camera upload)")
                    waiting = true
                    continue
                }
                val found = item
                ids.edit().putString(photoId.toString(), found.id).apply()
                var i = 0
                while (i < entries.size) {
                    val e = entries[i]
                    when (val c = e.change) {
                        is Change.Rename -> { drive.rename(found.id, c.name); i++ }
                        Change.Delete -> { drive.delete(found.id); ids.edit().remove(photoId.toString()).apply(); i++ }
                        is Change.Move -> { drive.move(found.id, c.folderId); i++ }
                        else -> {
                            // a run of tag / date / edit changes: one download, one upload
                            var j = i
                            while (j < entries.size && entries[j].change.let { it !is Change.Rename && it != Change.Delete && it !is Change.Move }) j++
                            val run = entries.subList(i, j)
                            // OneDrive changed it while uploading (still processing a new upload, or the PC's
                            // OneDrive saving it): start again from its new version.
                            var attempt = 0
                            while (true) {
                                var bytes = drive.download(found.id)
                                for (r in run) bytes = applyToBytes(bytes, r.change)
                                try {
                                    drive.upload(found.id, bytes)
                                    break
                                } catch (ex: OneDrive.GraphError) {
                                    if (ex.code != 409 || ++attempt >= 4) throw ex
                                    kotlinx.coroutines.delay(5_000L * attempt)
                                }
                            }
                            queue.remove(entries.subList(i, j).map { it.id }.toSet())
                            i = j
                            continue
                        }
                    }
                    queue.remove(setOf(e.id))
                }
            } catch (ex: Exception) {
                queue.setError(entries.map { it.id }.toSet(), ex.message ?: ex.toString())
                waiting = true
            }
        }
        if (waiting) Result.retry() else Result.success()
    }

    private fun applyToBytes(bytes: ByteArray, change: Change): ByteArray = when {
        change.isTag -> applyTags(bytes, change)
        change is Change.DateTaken -> {
            val tmp = File.createTempFile("date", if (Png.isPng(bytes)) ".png" else ".jpg", applicationContext.cacheDir)
            try { tmp.writeBytes(bytes); setDateInFile(tmp, change.exif); tmp.readBytes() } finally { tmp.delete() }
        }
        change is Change.Edit -> editImage(bytes, Adjustments.fromMap(change.adjustments), change.crop, Turn.fromList(change.turn),
            change.blur, change.blur?.let { SubjectModel.finder(applicationContext) })
        else -> bytes
    }
}
