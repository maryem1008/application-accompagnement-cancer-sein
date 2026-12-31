package tn.enit.accompagnement

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringArrayResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import org.json.JSONArray
import org.json.JSONObject
import java.time.LocalDate

private data class Loaded(val json: String? = null, val offline: Boolean = false, val failed: Boolean = false, val date: String? = null)

/** Public content only (directory and fiches): the last answer is kept for offline reading. */
@Composable
private fun cached(path: String): Loaded {
    val api = stringResource(R.string.api_url)
    val context = LocalContext.current
    var state by remember(path) { mutableStateOf(Loaded()) }
    LaunchedEffect(path) {
        val store = context.getSharedPreferences("public_cache", Context.MODE_PRIVATE)
        state = try {
            val json = send("GET", api, path, null, Session.token)
            store.edit().putString(path, json).putString("date:$path", java.time.LocalDate.now().toString()).apply()
            Loaded(json)
        } catch (e: ApiError) {
            if (e.status == 404) store.edit().remove(path).apply()
            Loaded(failed = true)
        } catch (e: Exception) {
            val old = store.getString(path, null)
            val valid = old?.let(::withoutExpired)
            Loaded(valid, offline = valid != null, failed = valid == null, date = store.getString("date:$path", null))
        }
    }
    return state
}

/** An expired fiche stays hidden offline too. */
private fun withoutExpired(json: String): String? {
    val today = java.time.LocalDate.now().toString()
    fun valid(item: JSONObject) = item.isNull("expiry_date") || item.getString("expiry_date") >= today
    if (!json.trimStart().startsWith("[")) return json.takeIf { valid(JSONObject(it)) }
    val all = JSONArray(json)
    return JSONArray((0 until all.length()).map { all.getJSONObject(it) }.filter(::valid)).toString()
}

private fun objects(json: String): List<JSONObject> {
    val array = JSONArray(json)
    return (0 until array.length()).map { array.getJSONObject(it) }
}

@Composable
private fun Status(state: Loaded) {
    if (state.json == null && !state.failed) LinearProgressIndicator(Modifier.fillMaxWidth())
    if (state.offline) Text(stringResource(R.string.offline_copy) + state.date?.let { " ($it)" }.orEmpty())
    if (state.failed) Text(stringResource(R.string.error_network), color = MaterialTheme.colorScheme.error)
}

@Composable
fun Library(initialQuery: String = "") {
    var selected by remember { mutableStateOf<String?>(null) }
    var query by remember { mutableStateOf(initialQuery) }
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(stringResource(R.string.library), style = MaterialTheme.typography.titleLarge)
        val id = selected
        if (id == null) {
            val state = cached("/api/v1/library?limit=100")
            OutlinedTextField(query, { query = it }, Modifier.fillMaxWidth(), singleLine = true,
                label = { Text(stringResource(R.string.search)) })
            Status(state)
            val items = state.json?.let(::objects).orEmpty().filter {
                it.getString("title").contains(query, true) || it.getString("topic").contains(query, true)
            }
            if (state.json != null && items.isEmpty()) Text(stringResource(R.string.no_result))
            items.forEach { item ->
                Card(Modifier.fillMaxWidth().clickable { selected = item.getString("content_id") }) {
                    Column(Modifier.padding(16.dp)) {
                        Text(item.getString("title"), style = MaterialTheme.typography.titleMedium)
                        Text(item.getString("topic") + " · " + item.getString("language"))
                        if (item.optBoolean("demo_only")) Text(stringResource(R.string.fictional))
                    }
                }
            }
        } else {
            val state = cached("/api/v1/library/$id")
            Status(state)
            state.json?.let { JSONObject(it) }?.let { item ->
                val expiry = item.optString("expiry_date")
                if (!item.isNull("expiry_date") && expiry < LocalDate.now().toString()) {
                    Text(stringResource(R.string.no_result))
                } else {
                    Text(item.getString("title"), style = MaterialTheme.typography.titleMedium)
                    if (item.optBoolean("demo_only")) Text(stringResource(R.string.fictional), color = MaterialTheme.colorScheme.error)
                    Text(item.getString("content_text"))
                    Text(stringResource(R.string.source, item.getString("source_reference")))
                    Text(stringResource(R.string.reviewed, item.optString("review_date")))
                    if (!item.isNull("evidence_level")) Text(stringResource(R.string.evidence, item.getString("evidence_level")))
                }
            }
            TextButton({ selected = null }) { Text(stringResource(R.string.back_to_list)) }
        }
    }
}

@Composable
fun Directory() {
    val context = LocalContext.current
    val types = listOf("Oncologie", "Psychologique", "Juridique", "Fertilité", "Financier", "Pairs",
        "Prothèses et perruques", "Transport", "Aide CNAM")
    val typeNames = stringArrayResource(R.array.service_types)
    val all = stringResource(R.string.all)
    var governorate by remember { mutableStateOf("") }
    var type by remember { mutableStateOf("") }
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(stringResource(R.string.directory), style = MaterialTheme.typography.titleLarge)
        Choice(R.string.governorate, listOf("" to all) + governorates, governorate) { governorate = it }
        Choice(R.string.service_type, listOf("" to all) + types.zip(typeNames), type) { type = it }
        val state = cached("/api/v1/organisations")
        Status(state)
        val items = state.json?.let(::objects).orEmpty().filter {
            (governorate.isEmpty() || it.getString("governorate") == governorate) &&
                (type.isEmpty() || it.getString("service_type") == type)
        }
        if (state.json != null && items.isEmpty()) Text(stringResource(R.string.no_result))
        items.forEach { item ->
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(item.getString("org_name"), style = MaterialTheme.typography.titleMedium)
                    if (!item.isNull("address")) Text(item.getString("address"))
                    Text(item.getString("contact_phone"))
                    val languages = item.getJSONArray("languages")
                    Text((0 until languages.length()).joinToString { languages.getString(it) })
                    if (!item.isNull("cost")) Text(stringResource(R.string.cost, item.getString("cost")))
                    Text(stringResource(R.string.verified, item.getString("verified_date")))
                    Button({
                        val dial = Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + item.getString("contact_phone")))
                        runCatching { context.startActivity(dial) }
                    }) { Text(stringResource(R.string.call)) }
                }
            }
        }
    }
}
