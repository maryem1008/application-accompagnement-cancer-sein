package tn.enit.accompagnement

import android.util.Base64
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import org.json.JSONObject

/** Only chooses which screen to show; the server checks the role on every request. */
fun staffRole(token: String): String = runCatching {
    JSONObject(String(Base64.decode(token.split(".")[1], Base64.URL_SAFE))).getString("role")
}.getOrDefault("")

private fun JSONObject.textOrEmpty(key: String) = if (isNull(key)) "" else getString(key)

@Composable
fun SafetyQueue(token: String) {
    val api = stringResource(R.string.api_url)
    var data by remember { mutableStateOf<JSONObject?>(null) }
    var reload by remember { mutableIntStateOf(0) }
    var failed by remember { mutableStateOf(false) }

    LaunchedEffect(reload) {
        try {
            data = JSONObject(send("GET", api, "/api/v1/backoffice/safety-events", null, token))
            failed = false
        } catch (e: Exception) {
            failed = true
        }
    }

    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(stringResource(R.string.safety_queue), style = MaterialTheme.typography.titleMedium)
        if (failed) Text(stringResource(R.string.error_network), color = MaterialTheme.colorScheme.error)
        TextButton({ reload++ }) { Text(stringResource(R.string.retry)) }
        val loaded = data ?: return@Column
        val events = loaded.getJSONArray("events")
        val list = loaded.getJSONArray("organisations")
        val organisations = listOf("" to stringResource(R.string.none_choice)) +
            (0 until list.length()).map { list.getJSONObject(it) }.map { it.getString("org_id") to it.getString("org_name") }
        if (events.length() == 0) Text(stringResource(R.string.no_alert))
        for (i in 0 until events.length()) {
            val event = events.getJSONObject(i)
            key(event.getString("event_id"), event.toString()) {
                EventCard(api, token, event, organisations) { reload++ }
            }
        }
    }
}

@Composable
private fun EventCard(api: String, token: String, event: JSONObject, organisations: List<Pair<String, String>>, onSaved: () -> Unit) {
    val scope = rememberCoroutineScope()
    var status by remember { mutableStateOf(event.getString("event_status")) }
    var action by remember { mutableStateOf(event.getString("action_taken")) }
    var outcome by remember { mutableStateOf(event.textOrEmpty("referral_outcome")) }
    var organisation by remember { mutableStateOf(event.textOrEmpty("org_id")) }
    var failed by remember { mutableStateOf(false) }
    val none = stringResource(R.string.none_choice)

    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(event.getString("severity") + " · " + event.getString("flagged"), style = MaterialTheme.typography.titleMedium)
            if (!event.isNull("reviewer_id")) Text(stringResource(R.string.handled_by, event.getString("reviewer_id")))
            if (!event.isNull("delay_minutes")) Text(stringResource(R.string.resolution_delay, event.getInt("delay_minutes")))
            Choice(R.string.event_status, listOf("Open", "In progress", "Resolved", "Closed").map { it to it }, status) { status = it }
            Choice(R.string.action_taken, listOf("Resource shared", "Human contacted", "Referral", "None needed").map { it to it }, action) { action = it }
            Choice(R.string.referral_org, organisations.let { all ->
                if (all.any { it.first == organisation }) all else all + (organisation to organisation)
            }, organisation) { organisation = it }
            Choice(R.string.referral_outcome, listOf("" to none) + listOf("Contacted", "Attended", "Unknown", "N/A", "Declined").map { it to it }, outcome) { outcome = it }
            Button({
                scope.launch {
                    try {
                        send("PATCH", api, "/api/v1/backoffice/safety-events/" + event.getString("event_id"), JSONObject()
                            .put("event_status", status).put("action_taken", action)
                            .put("referral_outcome", outcome.ifEmpty { null } ?: JSONObject.NULL)
                            .put("org_id", organisation.ifEmpty { null } ?: JSONObject.NULL), token)
                        onSaved()
                    } catch (e: Exception) {
                        failed = true
                    }
                }
            }, Modifier.fillMaxWidth()) { Text(stringResource(R.string.save)) }
            if (failed) Text(stringResource(R.string.error_server), color = MaterialTheme.colorScheme.error)
        }
    }
}
