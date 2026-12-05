package mm.companion

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

/**
 * Keyword sets made or changed on the phone: kept here and in OneDrive (Documents › Phone › Media Manager ›
 * phone-keyword-sets.json) until the PC has them (companion.json's "phone_applied", media_manager/phone_sets.py).
 */
class PhoneSets(context: Context) {
    private val prefs = context.getSharedPreferences("keyword-sets", Context.MODE_PRIVATE)

    data class SetChange(val time: Long, val set: String, val keywords: List<String>?, val renamedFrom: String = "")

    fun all(): List<SetChange> = parse(prefs.getString("pending", "[]") ?: "[]")

    private fun parse(array: String): List<SetChange> = runCatching {
        val a = JSONArray(array)
        (0 until a.length()).map { a.getJSONObject(it) }.map { o ->
            SetChange(o.getLong("time"), o.getString("set"),
                o.optJSONArray("keywords")?.let { k -> (0 until k.length()).map { k.getString(it) } }, o.optString("renamed_from"))
        }
    }.getOrDefault(emptyList())

    /**
     * This phone's changes and those already in OneDrive, together (so a change made before the app was
     * reinstalled, or that the PC hasn't picked up yet, is never lost or overwritten); the ones the PC has done
     * are dropped. OneDrive gets the whole list back if it was missing any. Needs a connection (it throws without).
     */
    fun exchange(drive: OneDrive, applied: Long) {
        val remote = drive.readText(FILE)?.let { runCatching { parse(JSONObject(it).getJSONArray("changes").toString()) }.getOrNull() }
            ?: emptyList()
        val merged = (all() + remote).distinctBy { "${it.time}|${it.set}" }.filter { it.time > applied }.sortedBy { it.time }
        save(merged)
        if (merged.toSet() != remote.filter { it.time > applied }.toSet()) drive.writeText(FILE, toJson(merged).toString())
    }

    fun add(change: SetChange) = save(all() + change)

    /** Forget the ones the PC has done. */
    fun forgetUpTo(time: Long) { if (time > 0) save(all().filter { it.time > time }) }

    private fun save(list: List<SetChange>) = prefs.edit().putString("pending", toJson(list).getJSONArray("changes").toString()).apply()

    /** What goes to OneDrive. */
    fun toJson(list: List<SetChange> = all()) = JSONObject().put("changes", JSONArray(list.map { c ->
        JSONObject().put("time", c.time).put("set", c.set).put("renamed_from", c.renamedFrom)
            .put("keywords", c.keywords?.let { JSONArray(it) } ?: JSONObject.NULL)
    }))

    /** The sets with the changes the PC doesn't have yet done to them (as phone_sets.apply does on the PC). */
    fun applyTo(sets: LinkedHashMap<String, List<String>>, after: Long): LinkedHashMap<String, List<String>> {
        var out = LinkedHashMap(sets)
        for (c in all().sortedBy { it.time }) {
            if (c.time <= after) continue
            val kws = c.keywords
            if (kws == null) { if (out.size > 1) out.remove(c.set); continue }
            if (c.renamedFrom.isNotEmpty() && c.renamedFrom != c.set && c.renamedFrom in out) {
                val next = LinkedHashMap<String, List<String>>()
                for ((k, v) in out) if (k == c.renamedFrom) next[c.set] = kws else if (k != c.set) next[k] = v
                out = next
            } else out[c.set] = kws
        }
        return out
    }

    companion object {
        const val FILE = "Documents/Phone/Media Manager/phone-keyword-sets.json"
    }
}

/**
 * Saved places (beside Location), both ways: the phone's in OneDrive (phone-places.json, with when they changed),
 * the PC's in companion.json ("location_places", "places_changed"). The later change wins (media_manager phone_sets).
 */
object PhonePlaces {
    const val FILE = "Documents/Phone/Media Manager/phone-places.json"

    private fun prefs(context: Context) = context.getSharedPreferences("places", Context.MODE_PRIVATE)

    fun changed(context: Context) = prefs(context).getLong("changed", 0)

    /** What goes to OneDrive (null if they've never been changed here). */
    fun toJson(context: Context): String? {
        val p = prefs(context)
        val list = p.getString("list", null) ?: return null
        if (p.getLong("changed", 0) == 0L) return null
        return JSONObject().put("changed", p.getLong("changed", 0)).put("places", JSONArray(list)).toString()
    }

    /** The PC's, if they changed after this phone's: kept here instead. True if they were. */
    fun adopt(context: Context, shared: Shared): Boolean {
        val pc = shared.placesJson ?: return false
        if (shared.placesChanged <= changed(context)) return false
        prefs(context).edit().putString("list", pc).putLong("changed", shared.placesChanged).apply()
        return true
    }
}
