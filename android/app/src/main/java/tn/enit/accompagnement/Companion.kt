package tn.enit.accompagnement

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.util.Base64
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.text.Normalizer
import java.time.Instant

private data class Entry(val text: String, val kind: String, val reply: JSONObject? = null)

private fun prefs(c: Context) = c.getSharedPreferences("companion", Context.MODE_PRIVATE)

/** Pending offline alerts are stored per account, without the message text. */
private fun alertKey(): String = runCatching {
    "alert_" + JSONObject(String(Base64.decode(Session.token!!.split(".")[1], Base64.URL_SAFE))).getString("sub")
}.getOrDefault("alert_unknown")

private fun normalize(s: String) = Normalizer.normalize(s.lowercase(), Normalizer.Form.NFKD)
    .replace(Regex("\\p{Mn}+"), "").replace("ـ", "").replace('ة', 'ه').replace('ى', 'ي').replace('’', '\'')

private fun isDistress(config: JSONObject?, text: String): Boolean {
    val words = config?.optJSONArray("distress_keywords") ?: return false
    val clean = " " + normalize(text).replace(Regex("[^\\p{L}\\p{N}'-]+"), " ") + " "
    return (0 until words.length()).any { clean.contains(" " + normalize(words.getString(it)) + " ") }
}

/** Refreshes the offline copy of the distress settings and sends a waiting alert. */
@Composable
fun CompanionSync() {
    val api = stringResource(R.string.api_url)
    val context = LocalContext.current
    LaunchedEffect(Session.token) {
        runCatching {
            prefs(context).edit().putString("config", send("GET", api, "/api/v1/companion/config", null, Session.token)).apply()
            val key = alertKey()
            prefs(context).getString(key, null)?.let {
                post(api, "/api/v1/companion/offline-alerts", JSONObject().put("occurred_at", it), Session.token)
                prefs(context).edit().remove(key).apply()
            }
        }
    }
}

@Composable
fun Companion(onDirectory: () -> Unit) {
    val api = stringResource(R.string.api_url)
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var text by remember { mutableStateOf("") }
    var session by remember { mutableStateOf<String?>(null) }
    var entries by remember { mutableStateOf(listOf<Entry>()) }
    var help by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    CompanionSync()
    val config = prefs(context).getString("config", null)?.let { JSONObject(it) }

    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(stringResource(R.string.companion), style = MaterialTheme.typography.titleLarge)
        Text(stringResource(R.string.companion_notice))
        OutlinedButton({ help = true }, Modifier.fillMaxWidth()) { Text(stringResource(R.string.need_help)) }
        entries.forEach { entry ->
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(entry.text, style = MaterialTheme.typography.titleMedium)
                    Answer(entry, api, onDirectory)
                }
            }
        }
        if (help) {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(stringResource(R.string.help_title), color = MaterialTheme.colorScheme.error,
                        style = MaterialTheme.typography.titleLarge)
                    val list = config?.optJSONArray("help_resources")
                    for (i in 0 until (list?.length() ?: 0)) {
                        val item = list!!.getJSONObject(i)
                        Text(item.getString("name"))
                        Button({
                            val dial = Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + item.getString("phone")))
                            runCatching { context.startActivity(dial) }
                        }) { Text(stringResource(R.string.call) + " " + item.getString("phone")) }
                    }
                    TextButton(onDirectory) { Text(stringResource(R.string.directory)) }
                }
            }
        }
        OutlinedTextField(text, { text = it.take(500) }, Modifier.fillMaxWidth(),
            label = { Text(stringResource(R.string.your_message)) })
        Button({
            val message = text.trim()
            val local = isDistress(config, message)
            if (local) help = true
            busy = true
            scope.launch {
                try {
                    val r = post(api, "/api/v1/companion/messages", JSONObject().put("text", message)
                        .put("session_id", session ?: JSONObject.NULL), Session.token)
                    session = r.getString("session_id")
                    if (r.getString("kind") == "distress") help = true
                    entries = entries + Entry(message, r.getString("kind"), r)
                    text = ""
                } catch (e: Exception) {
                    if (local && e !is ApiError) {
                        prefs(context).edit().putString(alertKey(), Instant.now().toString()).apply()
                    }
                    entries = entries + Entry(message, if (local) "distress" else "offline")
                }
                busy = false
            }
        }, Modifier.fillMaxWidth().heightIn(min = 52.dp), enabled = !busy && text.isNotBlank()) {
            Text(stringResource(R.string.send))
        }
    }
}

@Composable
private fun Answer(entry: Entry, api: String, onDirectory: () -> Unit) {
    val scope = rememberCoroutineScope()
    var rating by remember { mutableIntStateOf(0) }
    val card = entry.reply?.optJSONObject("card")
    if (card != null) {
        Text(card.getString("title"))
        if (card.optBoolean("demo_only")) Text(stringResource(R.string.fictional), color = MaterialTheme.colorScheme.error)
        Text(card.getString("content_text"))
        Text(stringResource(R.string.source, card.getString("source_reference")))
    } else {
        Text(stringResource(when (entry.kind) {
            "distress" -> R.string.reply_distress
            "medical" -> R.string.reply_medical
            "none" -> R.string.reply_none
            else -> R.string.error_network
        }))
    }
    if (entry.kind == "none" || entry.kind == "offline") TextButton(onDirectory) { Text(stringResource(R.string.directory)) }
    entry.reply?.let { reply ->
        Text(stringResource(R.string.rate))
        Row(Modifier.fillMaxWidth()) {
            (1..5).forEach { n ->
                TextButton({
                    scope.launch {
                        runCatching {
                            post(api, "/api/v1/companion/messages/${reply.getString("message_id")}/feedback",
                                JSONObject().put("rating", n), Session.token)
                            rating = n
                        }
                    }
                }, Modifier.weight(1f).semantics { contentDescription = "$n / 5" }) { Text(if (n <= rating) "★" else "☆") }
            }
        }
    }
}
