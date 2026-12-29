package mm.companion

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import mm.core.XmpFields
import mm.core.readFields
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.time.Instant
import java.time.LocalDateTime
import java.time.ZoneId

/**
 * Photos in OneDrive's Camera Roll, browsed straight from OneDrive. What's listed, small pictures and opened
 * photos are kept on the phone (the app's cache), so they're still there with no connection; changes are made
 * to the phone's copy and queued for OneDrive like every other change (SyncQueue).
 */
class CloudPhotos(private val context: Context, private val drive: OneDrive) {
    private val dir = File(context.cacheDir, "onedrive").apply { mkdirs() }

    init {  // the folder lists of 0.1.23–0.1.25 (all of Pictures): not used any more
        listOf("pictures.json", "folders-v3.json").forEach { File(dir, it).delete() }
    }
    private val prefs = context.getSharedPreferences("onedrive", Context.MODE_PRIVATE)

    /** OneDrive only on Wi-Fi (Settings). */
    var wifiOnly: Boolean
        get() = prefs.getBoolean("wifi_only", false)
        set(value) = prefs.edit().putBoolean("wifi_only", value).apply()

    /** OneDrive can be used now: connected, and on Wi-Fi if that's asked for. */
    fun online(): Boolean {
        val cm = context.getSystemService(ConnectivityManager::class.java) ?: return false
        val caps = cm.getNetworkCapabilities(cm.activeNetwork) ?: return false
        if (!caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)) return false
        return !wifiOnly || caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)
    }

    fun unmetered(): Boolean {
        val cm = context.getSystemService(ConnectivityManager::class.java) ?: return false
        return cm.getNetworkCapabilities(cm.activeNetwork)?.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED) == true
    }

    fun whyOffline(): String = if (wifiOnly) "Not on Wi-Fi (OneDrive is set to Wi-Fi only)" else "No internet connection"

    // ---------------------------------------------------------------- folders
    /** Camera Roll and its folders (years, and their months), from OneDrive, or as last seen. Each one shows the
     *  photos in its subfolders too (the user's rule, like the PC since 0.7.152), so its count includes them. */
    fun folders(online: Boolean): List<Folder> {
        val saved = File(dir, "folders.json")
        if (online) {
            val root = drive.cameraRoll()
            val out = mutableListOf<Folder>()
            val top = drive.children(root.id)
            val years = mutableListOf<Folder>()
            for (y in top.filter { it.folder }.sortedByDescending { it.name }) {
                val inside = drive.children(y.id)
                val subs = inside.filter { it.folder }.sortedByDescending { it.name }
                val months = subs.map { m -> Folder(CLOUD + m.id, "Camera Roll › ${y.name} › ${m.name}", m.childCount) }
                years.add(Folder(CLOUD + y.id, "Camera Roll › ${y.name}", inside.count { !it.folder } + months.sumOf { it.count }))
                years.addAll(months)
            }
            out.add(Folder(CLOUD + root.id, "Camera Roll", top.count { !it.folder } +
                years.filter { it.name.count { c -> c == '›' } == 1 }.sumOf { it.count }))
            out.addAll(years)
            saved.writeText(JSONArray(out.map { JSONObject().put("id", it.id).put("name", it.name).put("count", it.count) }).toString())
            return out
        }
        if (!saved.exists()) throw IOException(whyOffline())
        val a = JSONArray(saved.readText())
        return (0 until a.length()).map { a.getJSONObject(it) }.map { Folder(it.getString("id"), it.getString("name"), it.getInt("count")) }
    }

    // ---------------------------------------------------------------- where photos can be moved to
    /** Pictures › 2026 and 2027 (the user's choice): photos are moved into them or their folders, but they're never
     *  opened here, so nothing in them is downloaded; only their folders' names are read, when asked for. */
    fun moveRoots(online: Boolean): List<Folder> {
        val saved = File(dir, "move-roots.json")
        if (online) {
            val out = MOVE_TO.mapNotNull { drive.inPictures(it) }.map { Folder(CLOUD + it.id, it.name, 0, "Pictures/${it.name}", 0) }
            saved.writeText(JSONArray(out.map { JSONObject().put("id", it.id).put("name", it.name).put("path", it.path) }).toString())
            return out
        }
        if (!saved.exists()) throw IOException(whyOffline())
        val a = JSONArray(saved.readText())
        return (0 until a.length()).map { a.getJSONObject(it) }.map { Folder(it.getString("id"), it.getString("name"), 0, it.optString("path"), 0) }
    }

    /** The folders directly inside one (names only), A–Z. */
    fun subfolders(parent: Folder): List<Folder> =
        drive.subfolders(parent.id.removePrefix(CLOUD)).sortedBy { it.name.lowercase() }
            .map { Folder(CLOUD + it.id, it.name, 0, "${parent.path}/${it.name}", parent.depth + 1) }

    fun newFolder(parent: Folder, name: String): String = drive.newFolder(parent.id.removePrefix(CLOUD), name)

    // ---------------------------------------------------------------- photos
    /** The photos in a folder (newest first), from OneDrive, or as last seen. */
    fun photos(folder: Folder, online: Boolean): List<Photo> {
        val id = folder.id.removePrefix(CLOUD)
        val saved = File(dir, "list-$id.json")
        val entries: JSONArray = if (online) {
            val a = JSONArray()
            everything(id).filter { !it.folder && (it.mime.startsWith("image/") || it.mime.startsWith("video/")) }.forEach { e ->
                val video = e.mime.startsWith("video/")
                // OneDrive hasn't read a date taken from a photo (yet; e.g. just changed): read it from the file.
                // (A video: when it was made, from OneDrive; its file isn't read.)
                val taken = e.taken ?: if (video) null else runCatching { exifDate(drive.head(e.id, 128 * 1024))?.toString() }.getOrNull()
                a.put(JSONObject().put("id", e.id).put("name", e.name).put("mime", e.mime).put("taken", taken ?: "")
                    .put("modified", e.modified).put("tag", e.tag).put("duration", e.duration).put("created", e.created))
            }
            saved.writeText(a.toString())
            a
        } else {
            if (!saved.exists()) throw IOException(whyOffline())
            JSONArray(saved.readText())
        }
        return (0 until entries.length()).map { entries.getJSONObject(it) }.map { o ->
            val item = o.getString("id")
            val name = o.getString("name")
            val modified = runCatching { Instant.parse(o.getString("modified")).epochSecond }.getOrDefault(0L)
            val copy = file(item, o.getString("tag"), name)
            // The phone's copy's own date first (changed here, maybe not in OneDrive yet), then OneDrive's.
            val taken = (if (copy.exists()) runCatching { exifDate(copy.readBytes(128 * 1024)) }.getOrNull() else null)
                ?: wallTime(o.optString("taken"))
            val created = runCatching { Instant.parse(o.optString("created")).toEpochMilli() }.getOrDefault(0L)
            val video = o.getString("mime").startsWith("video/")
            Photo(cloudPhotoId(item), copy.path, name,
                taken?.atZone(ZoneId.systemDefault())?.toInstant()?.toEpochMilli() ?: (if (video) created else 0L),
                modified, o.getString("mime"), cloudId = item, durationMs = o.optLong("duration"))
        }.sortedByDescending { if (it.takenMillis > 0) it.takenMillis else it.modified * 1000 }
    }

    /** What's in a folder and in all its subfolders (the user's rule: Camera Roll's subfolders are always shown;
     *  not hidden ones, at most [deep] levels down). */
    private fun everything(id: String, deep: Int = 6): List<OneDrive.Entry> {
        val here = drive.children(id)
        val out = here.filter { !it.folder }.toMutableList()
        if (deep > 0) {
            here.filter { it.folder && !it.name.startsWith(".") }.forEach { out.addAll(everything(it.id, deep - 1)) }
        }
        return out
    }

    /** Where the phone keeps its copy: one per version of the file in OneDrive (a newer one is downloaded again,
     *  and changes made here stay in this one until they're uploaded). */
    private fun file(item: String, tag: String, name: String): File =
        File(dir, "photos/$item/${fnv(tag).toULong().toString(16)}.${name.substringAfterLast('.', "jpg").lowercase()}")

    private fun File.readBytes(n: Int): ByteArray = inputStream().use { it.readNBytesCompat(n) }

    private fun java.io.InputStream.readNBytesCompat(n: Int): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        val buf = ByteArray(16 * 1024)
        while (out.size() < n) {
            val r = read(buf, 0, minOf(buf.size, n - out.size()))
            if (r < 0) break
            out.write(buf, 0, r)
        }
        return out.toByteArray()
    }

    fun isLocal(p: Photo) = File(p.path).exists()

    /** Downloads the photo if the phone doesn't have it yet. */
    fun fetch(p: Photo) {
        val f = File(p.path)
        if (f.exists()) return
        f.parentFile?.listFiles()?.forEach { it.delete() }  // an older version
        f.parentFile?.mkdirs()
        val tmp = File(f.path + ".part")
        tmp.writeBytes(drive.download(p.cloudId!!))
        tmp.renameTo(f)
    }

    /** Forget the phone's copy (deleted). */
    fun forget(p: Photo) {
        File(p.path).parentFile?.deleteRecursively()
        thumbFile(p).delete()
    }

    fun thumbnail(p: Photo, online: Boolean): Bitmap? {
        val f = File(p.path)
        if (f.exists() && !p.isVideo) return runCatching { decodePreview(f.readBytes(), 320) }.getOrNull()  // changed here: as it is now
        val t = thumbFile(p)
        if (!t.exists()) {
            if (!online) return null
            val bmp = decodePreview(drive.thumbnail(p.cloudId!!), 320) ?: return null
            t.parentFile?.mkdirs()
            t.outputStream().use { bmp.compress(Bitmap.CompressFormat.JPEG, 85, it) }
            return bmp
        }
        return BitmapFactory.decodeFile(t.path)
    }

    /** Any small picture of this OneDrive file kept on the phone (for the Sync list). */
    fun anyThumbnail(item: String): Bitmap? =
        File(dir, "thumbs").listFiles { f -> f.name.startsWith("$item-") }?.maxByOrNull { it.lastModified() }
            ?.let { BitmapFactory.decodeFile(it.path) }

    private fun thumbFile(p: Photo) = File(dir, "thumbs/${p.cloudId}-${File(p.path).nameWithoutExtension}.jpg")

    /** The tags, from the start of the file in OneDrive (not downloaded yet). */
    fun fields(p: Photo): XmpFields {
        if (!p.canChange) return XmpFields()
        val head = drive.head(p.cloudId!!, if (p.isPng) 4 * 1024 * 1024 else 256 * 1024)
        return runCatching { readFields(head) }.getOrDefault(XmpFields())
    }

    companion object {
        const val CLOUD = "cloud:"

        /** The folders in Pictures that photos can be moved into (the user's choice). */
        val MOVE_TO = listOf("2026", "2027")

        /** A photo id for a OneDrive file (negative, so never the same as a phone photo's). */
        fun cloudPhotoId(item: String): Long = fnv(item) or Long.MIN_VALUE

        fun fnv(s: String): Long {
            var h = -0x340d631b7bdddcdbL
            for (c in s) { h = h xor c.code.toLong(); h *= 0x100000001b3L }
            return h
        }

        /** OneDrive's date taken is the camera's clock time (marked as UTC). */
        /** The EXIF date taken in the start of a JPEG/PNG file. */
        fun exifDate(head: ByteArray): LocalDateTime? {
            val exif = androidx.exifinterface.media.ExifInterface(java.io.ByteArrayInputStream(head))
            val text = exif.getAttribute(androidx.exifinterface.media.ExifInterface.TAG_DATETIME_ORIGINAL)
                ?: exif.getAttribute(androidx.exifinterface.media.ExifInterface.TAG_DATETIME_DIGITIZED) ?: return null
            return runCatching { LocalDateTime.parse(text.trim(), EXIF_DATE) }.getOrNull()
        }

        fun wallTime(text: String?): LocalDateTime? = text?.takeIf { it.isNotEmpty() }?.let {
            runCatching { LocalDateTime.parse(it.removeSuffix("Z").substringBefore('+').take(19)) }.getOrNull()
        }
    }
}
