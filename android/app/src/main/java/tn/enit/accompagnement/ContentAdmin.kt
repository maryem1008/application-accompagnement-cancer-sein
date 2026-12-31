package tn.enit.accompagnement

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

private val cardFields = listOf("title" to R.string.field_title, "topic" to R.string.field_topic,
    "content_text" to R.string.field_text, "source_reference" to R.string.field_source)
private val orgFields = listOf("org_name" to R.string.field_name, "service_type" to R.string.field_service,
    "contact_phone" to R.string.field_phone)

/** Content team: drafts and directory. Clinical reviewer: approval and withdrawal. */
@Composable
fun ContentAdmin(token: String, role: String) {
    val api = stringResource(R.string.api_url)
    val scope = rememberCoroutineScope()
    var directory by remember { mutableStateOf(false) }
    var items by remember { mutableStateOf(listOf<JSONObject>()) }
    var form by remember { mutableStateOf<Map<String, String>?>(null) }
    var reload by remember { mutableIntStateOf(0) }
    var failed by remember { mutableStateOf(false) }
    val path = "/api/v1/backoffice/" + if (directory) "organisations" else "content"

    LaunchedEffect(path, reload) {
        try {
            val array = JSONArray(send("GET", api, path, null, token))
            items = (0 until array.length()).map { array.getJSONObject(it) }
            failed = false
        } catch (e: Exception) {
            failed = true
        }
    }

    fun submit(method: String, target: String, body: JSONObject) {
        scope.launch {
            try {
                send(method, api, target, body, token)
                form = null
                failed = false
                reload++
            } catch (e: Exception) {
                failed = true
            }
        }
    }

    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (failed) Text(stringResource(R.string.admin_failed), color = MaterialTheme.colorScheme.error)
        if (role == "Content team" && form == null) {
            TextButton({ items = emptyList(); directory = !directory }) {
                Text(stringResource(if (directory) R.string.library else R.string.directory))
            }
            Button({ form = emptyMap() }) { Text(stringResource(R.string.add_item)) }
        }
        val current = form
        if (current != null) {
            fun value(key: String, default: String = "") = current[key] ?: default
            val fields = if (directory) orgFields else cardFields
            fields.forEach { (key, label) ->
                OutlinedTextField(value(key), { form = current + (key to it) }, Modifier.fillMaxWidth(),
                    label = { Text(stringResource(label)) })
            }
            if (directory) {
                Choice(R.string.governorate, governorates, value("governorate", "TN-11")) { form = current + ("governorate" to it) }
                Choice(R.string.verification, listOf("Phone call", "Site visit", "Partner confirmation").map { it to it },
                    value("verification_method", "Phone call")) { form = current + ("verification_method" to it) }
            } else {
                Choice(R.string.language, listOf("French", "Darija", "MSA").map { it to it }, value("language", "French")) {
                    form = current + ("language" to it)
                }
            }
            Button({
                val body = JSONObject()
                fields.forEach { body.put(it.first, value(it.first)) }
                if (directory) {
                    body.put("governorate", value("governorate", "TN-11"))
                        .put("verification_method", value("verification_method", "Phone call"))
                    val id = current["org_id"]
                    submit(if (id == null) "POST" else "PUT", if (id == null) path else "$path/$id", body)
                } else {
                    body.put("language", value("language", "French"))
                    current["content_id"]?.let { body.put("replaces", it) }
                    submit("POST", path, body)
                }
            }, Modifier.fillMaxWidth()) { Text(stringResource(R.string.save)) }
            TextButton({ form = null; failed = false }) { Text(stringResource(R.string.cancel)) }
        } else items.forEach { item ->
            fun edit() {
                form = item.keys().asSequence().filter { !item.isNull(it) }.associateWith { item.getString(it) }
            }
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (directory) {
                        Text(item.getString("org_name"), style = MaterialTheme.typography.titleMedium)
                        Text(item.getString("contact_phone") + " · " + item.getString("verified_date"))
                        if (item.getBoolean("stale")) Text(stringResource(R.string.stale), color = MaterialTheme.colorScheme.error)
                        OutlinedButton({ edit() }) { Text(stringResource(R.string.edit_verify)) }
                    } else {
                        val status = item.getString("approval_status")
                        Text(item.getString("title") + " (" + item.getString("content_version") + ")", style = MaterialTheme.typography.titleMedium)
                        Text(item.getString("content_id") + " · " + status)
                        if (!item.isNull("clinical_reviewer")) Text(item.getString("clinical_reviewer") + " · " + item.getString("review_date"))
                        if (role == "Clinical reviewer" && status != "Retired") {
                            Text(item.getString("content_text"))
                            Text(stringResource(R.string.source, item.getString("source_reference")))
                            val target = "$path/${item.getString("content_id")}/decision"
                            if (status == "Draft") Button({ submit("POST", target, JSONObject().put("approve", true)) }) {
                                Text(stringResource(R.string.approve))
                            }
                            OutlinedButton({ submit("POST", target, JSONObject().put("approve", false)) }) {
                                Text(stringResource(R.string.retire))
                            }
                        }
                        if (role == "Content team") OutlinedButton({ edit() }) { Text(stringResource(R.string.new_version)) }
                    }
                }
            }
        }
    }
}
