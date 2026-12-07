package mm.core

/** A phone release on GitHub: android-<version>, with the APK. */
data class AppRelease(val version: String, val url: String)

/** "0.1.45" → [0, 1, 45], for comparing versions as numbers. */
fun versionParts(v: String): List<Int> = Regex("\\d+").findAll(v).take(4).map { it.value.toInt() }.toList()

fun isNewer(version: String, than: String): Boolean {
    val a = versionParts(version)
    val b = versionParts(than)
    for (i in 0 until maxOf(a.size, b.size)) {
        val x = a.getOrElse(i) { 0 }
        val y = b.getOrElse(i) { 0 }
        if (x != y) return x > y
    }
    return false
}

/**
 * The newest phone release that's newer than [current], from GitHub's list of releases as (tag, APK address or null)
 * pairs. The PC's releases (plain version tags) share the list and are skipped.
 */
fun newestPhoneRelease(releases: List<Pair<String, String?>>, current: String): AppRelease? =
    releases.mapNotNull { (tag, url) ->
        if (!tag.startsWith("android-") || url == null) null else AppRelease(tag.removePrefix("android-"), url)
    }.filter { versionParts(it.version).isNotEmpty() && isNewer(it.version, current) }
        .reduceOrNull { best, r -> if (isNewer(r.version, best.version)) r else best }
