package tn.enit.accompagnement

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

/** Kept in memory only: closing the app signs the user out. */
object Session {
    var token by mutableStateOf<String?>(null)
}

private data class ConsentRecord(val id: String, val purpose: String, val status: String)

@Composable
fun Login() {
    val api = stringResource(R.string.api_url)
    val scope = rememberCoroutineScope()
    var phone by rememberSaveable { mutableStateOf("+216") }
    var challenge by rememberSaveable { mutableStateOf("") }
    var demoCode by rememberSaveable { mutableStateOf("") }
    var code by rememberSaveable { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<Int?>(null) }

    fun submit(block: suspend () -> Unit) {
        busy = true
        error = null
        scope.launch {
            try {
                block()
            } catch (e: ApiError) {
                error = if (e.status in listOf(401, 404, 429)) R.string.error_login else R.string.error_server
            } catch (e: Exception) {
                error = R.string.error_network
            } finally {
                busy = false
            }
        }
    }

    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (challenge.isEmpty()) {
            OutlinedTextField(
                phone, { phone = it }, Modifier.fillMaxWidth(), singleLine = true,
                label = { Text(stringResource(R.string.phone)) },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone),
            )
            Button({
                submit {
                    val r = post(api, "/api/v1/sms-login/request-code", JSONObject().put("phone_number", phone))
                    demoCode = r.optString("simulated_code")
                    challenge = r.getString("challenge_id")
                }
            }, Modifier.fillMaxWidth().heightIn(min = 52.dp), enabled = !busy) {
                Text(stringResource(R.string.send_code))
            }
        } else {
            if (demoCode.isNotEmpty()) Text(stringResource(R.string.demo_code, demoCode))
            OutlinedTextField(
                code, { code = it.filter(Char::isDigit).take(6) }, Modifier.fillMaxWidth(), singleLine = true,
                label = { Text(stringResource(R.string.sms_code)) },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
            )
            Button({
                submit {
                    Session.token = post(api, "/api/v1/sms-login/verify-code",
                        JSONObject().put("challenge_id", challenge).put("code", code)).getString("access_token")
                }
            }, Modifier.fillMaxWidth().heightIn(min = 52.dp), enabled = !busy && code.length == 6) {
                Text(stringResource(R.string.verify))
            }
            TextButton({ challenge = ""; code = ""; error = null }) { Text(stringResource(R.string.change_number)) }
        }
        if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
        error?.let { Text(stringResource(it), color = MaterialTheme.colorScheme.error) }
    }
}

@Composable
fun MyData() {
    val api = stringResource(R.string.api_url)
    val scope = rememberCoroutineScope()
    var consents by remember { mutableStateOf<List<ConsentRecord>?>(null) }
    var toWithdraw by remember { mutableStateOf<ConsentRecord?>(null) }
    var error by remember { mutableStateOf<Int?>(null) }
    var reload by remember { mutableIntStateOf(0) }

    fun failure(e: Exception) {
        error = when {
            e !is ApiError -> R.string.error_network
            e.status == 401 -> R.string.error_session
            else -> R.string.error_server
        }
    }

    LaunchedEffect(reload) {
        try {
            val list = JSONArray(send("GET", api, "/api/v1/consents", null, Session.token))
            consents = (0 until list.length()).map { list.getJSONObject(it) }.map {
                ConsentRecord(it.getString("consent_id"), it.getString("consent_purpose"), it.getString("consent_status"))
            }
            error = null
        } catch (e: Exception) {
            failure(e)
        }
    }

    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(stringResource(R.string.my_data), style = MaterialTheme.typography.titleLarge)
        if (consents == null && error == null) LinearProgressIndicator(Modifier.fillMaxWidth())
        consents?.forEach { consent ->
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(purposeName(consent.purpose), style = MaterialTheme.typography.titleMedium)
                    val given = consent.status == "Given"
                    Text(stringResource(if (given) R.string.accepted else R.string.withdrawn))
                    if (given && consent.purpose != "Service use") {
                        OutlinedButton({ toWithdraw = consent }) { Text(stringResource(R.string.withdraw)) }
                    }
                }
            }
        }
        error?.let {
            Text(stringResource(it), color = MaterialTheme.colorScheme.error)
            TextButton({ error = null; reload++ }) { Text(stringResource(R.string.retry)) }
        }
    }

    toWithdraw?.let { consent ->
        AlertDialog(
            onDismissRequest = { toWithdraw = null },
            title = { Text(purposeName(consent.purpose)) },
            text = { Text(stringResource(R.string.withdraw_confirm)) },
            confirmButton = {
                TextButton({
                    toWithdraw = null
                    scope.launch {
                        try {
                            post(api, "/api/v1/consents/${consent.id}/withdraw", JSONObject(), Session.token)
                            reload++
                        } catch (e: Exception) {
                            failure(e)
                        }
                    }
                }) { Text(stringResource(R.string.withdraw)) }
            },
            dismissButton = { TextButton({ toWithdraw = null }) { Text(stringResource(R.string.cancel)) } },
        )
    }
}

@Composable
private fun purposeName(purpose: String) = when (purpose) {
    "Service use" -> stringResource(R.string.service_title)
    "Health data" -> stringResource(R.string.health_title)
    "Survey" -> stringResource(R.string.survey_title)
    else -> purpose
}
