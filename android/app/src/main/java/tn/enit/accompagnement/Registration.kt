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
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

class ApiError(val status: Int) : Exception()

suspend fun send(method: String, base: String, path: String, body: JSONObject?, token: String?): String =
    withContext(Dispatchers.IO) {
        val c = URL(base + path).openConnection() as HttpURLConnection
        try {
            c.requestMethod = method
            c.connectTimeout = 10_000
            c.readTimeout = 10_000
            if (token != null) c.setRequestProperty("Authorization", "Bearer $token")
            if (body != null) {
                c.doOutput = true
                c.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                c.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            }
            if (c.responseCode !in 200..299) throw ApiError(c.responseCode)
            c.inputStream.bufferedReader().use { it.readText() }
        } finally {
            c.disconnect()
        }
    }

suspend fun post(base: String, path: String, body: JSONObject, token: String? = null): JSONObject =
    JSONObject(send("POST", base, path, body, token))

private val ageBands = listOf("18–29", "30–39", "40–49", "50–59", "60+")
private val languages = listOf("French", "MSA", "Darija", "Mixed")
private val governorates = listOf(
    "11" to "Tunis", "12" to "Ariana", "13" to "Ben Arous", "14" to "Manouba", "21" to "Nabeul",
    "22" to "Zaghouan", "23" to "Bizerte", "31" to "Béja", "32" to "Jendouba", "33" to "Le Kef",
    "34" to "Siliana", "41" to "Kairouan", "42" to "Kasserine", "43" to "Sidi Bouzid",
    "51" to "Sousse", "52" to "Monastir", "53" to "Mahdia", "61" to "Sfax", "71" to "Gafsa",
    "72" to "Tozeur", "73" to "Kébili", "81" to "Gabès", "82" to "Médenine", "83" to "Tataouine",
).map { "TN-${it.first}" to it.second }

@Composable
fun Registration(healthAccepted: Boolean, surveyAccepted: Boolean) {
    val api = stringResource(R.string.api_url)
    val scope = rememberCoroutineScope()
    var age by rememberSaveable { mutableStateOf(ageBands[0]) }
    var governorate by rememberSaveable { mutableStateOf("TN-11") }
    var language by rememberSaveable { mutableStateOf("French") }
    var phone by rememberSaveable { mutableStateOf("+216") }
    var challenge by rememberSaveable { mutableStateOf("") }
    var demoCode by rememberSaveable { mutableStateOf("") }
    var code by rememberSaveable { mutableStateOf("") }
    var done by rememberSaveable { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<Int?>(null) }

    fun run(block: suspend () -> Unit) {
        busy = true
        error = null
        scope.launch {
            try {
                block()
            } catch (e: ApiError) {
                error = when (e.status) {
                    409 -> R.string.error_exists
                    401, 429 -> R.string.error_code
                    422 -> R.string.error_input
                    else -> R.string.error_server
                }
            } catch (e: Exception) {
                error = R.string.error_network
            } finally {
                busy = false
            }
        }
    }

    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (done) {
            Text(stringResource(R.string.account_created), style = MaterialTheme.typography.titleLarge)
        } else if (challenge.isEmpty()) {
            Choice(R.string.age_band, ageBands.map { it to it }, age) { age = it }
            Choice(R.string.governorate, governorates, governorate) { governorate = it }
            Choice(R.string.language, languages.map { it to it }, language) { language = it }
            OutlinedTextField(
                phone, { phone = it }, Modifier.fillMaxWidth(), singleLine = true,
                label = { Text(stringResource(R.string.phone)) },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Phone),
            )
            Button({
                run {
                    val r = post(api, "/api/v1/registration/request-code", JSONObject()
                        .put("phone_number", phone).put("age_band", age)
                        .put("governorate", governorate).put("preferred_language", language)
                        .put("age_confirmed_18plus", true).put("service_consent_given", true)
                        .put("service_consent_version", "v1.0"))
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
                run {
                    val token = post(api, "/api/v1/registration/verify-code",
                        JSONObject().put("challenge_id", challenge).put("code", code)).getString("access_token")
                    for ((purpose, accepted) in listOf("Health data" to healthAccepted, "Survey" to surveyAccepted)) {
                        post(api, "/api/v1/consents", JSONObject()
                            .put("consent_purpose", purpose).put("consent_version", "v1.0")
                            .put("status", if (accepted) "Given" else "Refused"), token)
                    }
                    done = true
                    Session.token = token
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
private fun Choice(label: Int, options: List<Pair<String, String>>, selected: String, onSelect: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        OutlinedButton({ open = true }, Modifier.fillMaxWidth().heightIn(min = 52.dp)) {
            Text(stringResource(label) + " : " + options.first { it.first == selected }.second)
        }
        DropdownMenu(open, { open = false }) {
            options.forEach { (value, name) ->
                DropdownMenuItem({ Text(name) }, { onSelect(value); open = false })
            }
        }
    }
}
