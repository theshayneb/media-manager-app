package mm.companion

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * The phone's settings, a copy in OneDrive (Documents › Phone › Media Manager › phone-settings.json): favourite
 * folders, Wi-Fi only, the Microsoft app ID, folded weeks, the last edit, keyword-set changes, and the changes still
 * waiting for OneDrive. Written at every sync; read back once after signing in on a fresh install.
 * (The sign-in itself is never copied.)
 */
object PhoneBackup {
    const val FILE = "Documents/Phone/Media Manager/phone-settings.json"
    private val PREFS = listOf("folders", "onedrive", "grid", "edit", "keyword-sets", "original-names", "onedrive-items", "steam", "places")
    private val SECRET = setOf("refresh", "access", "expires", "account", "pending")  // OneDrive's sign-in: never copied

    fun toJson(context: Context): String {
        val out = JSONObject()
        for (name in PREFS) {
            val o = JSONObject()
            for ((k, v) in context.getSharedPreferences(name, Context.MODE_PRIVATE).all) {
                if (name == "onedrive" && k in SECRET) continue
                when (v) {
                    is Set<*> -> o.put(k, JSONObject().put("set", JSONArray(v.toList())))
                    is Long -> o.put(k, JSONObject().put("long", v))
                    else -> o.put(k, v)
                }
            }
            out.put(name, o)
        }
        val queue = File(context.filesDir, "sync-queue.json")
        if (queue.exists()) out.put("sync-queue", queue.readText())
        return out.toString()
    }

    /** Put the copy back (only what this phone doesn't have yet: nothing here is overwritten). */
    fun restore(context: Context, text: String) {
        val all = JSONObject(text)
        for (name in PREFS) {
            val o = all.optJSONObject(name) ?: continue
            val prefs = context.getSharedPreferences(name, Context.MODE_PRIVATE)
            val e = prefs.edit()
            for (k in o.keys()) {
                if (prefs.contains(k) || (name == "onedrive" && k in SECRET)) continue
                when (val v = o.get(k)) {
                    is JSONObject -> when {
                        v.has("set") -> e.putStringSet(k, v.getJSONArray("set").let { a -> (0 until a.length()).map { a.getString(it) }.toSet() })
                        v.has("long") -> e.putLong(k, v.getLong("long"))
                    }
                    is Boolean -> e.putBoolean(k, v)
                    is Int -> e.putInt(k, v)
                    is Double -> e.putFloat(k, v.toFloat())
                    else -> e.putString(k, v.toString())
                }
            }
            e.apply()
        }
        val queue = File(context.filesDir, "sync-queue.json")
        if (!queue.exists() && all.has("sync-queue")) queue.writeText(all.getString("sync-queue"))
    }
}
