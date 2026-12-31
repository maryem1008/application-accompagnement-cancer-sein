package tn.enit.accompagnement

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

/** Staff tokens stay in this screen only: leaving it signs the staff member out. */
@Composable
fun Backoffice() {
    val api = stringResource(R.string.api_url)
    val scope = rememberCoroutineScope()
    var login by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var code by remember { mutableStateOf("") }
    var preauth by remember { mutableStateOf<String?>(null) }
    var token by remember { mutableStateOf<String?>(null) }
    var requests by remember { mutableStateOf<List<JSONObject>?>(null) }
    var toDelete by remember { mutableStateOf<String?>(null) }
    var error by remember { mutableStateOf<Int?>(null) }

    fun attempt(block: suspend () -> Unit) {
        error = null
        scope.launch {
            try {
                block()
            } catch (e: ApiError) {
                error = when (e.status) {
                    401 -> R.string.staff_refused
                    403 -> R.string.no_access
                    429 -> R.string.staff_locked
                    else -> R.string.error_server
                }
            } catch (e: Exception) {
                error = R.string.error_network
            }
        }
    }

    suspend fun load() {
        val list = JSONArray(send("GET", api, "/api/v1/backoffice/deletion-requests", null, token))
        requests = (0 until list.length()).map { list.getJSONObject(it) }
    }

    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(stringResource(R.string.staff_space), style = MaterialTheme.typography.titleLarge)
        if (token == null && preauth == null) {
            OutlinedTextField(login, { login = it }, Modifier.fillMaxWidth(), singleLine = true,
                label = { Text(stringResource(R.string.staff_login)) })
            OutlinedTextField(password, { password = it }, Modifier.fillMaxWidth(), singleLine = true,
                label = { Text(stringResource(R.string.staff_password)) },
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password))
            Button({
                attempt {
                    val r = post(api, "/api/v1/staff-auth/login",
                        JSONObject().put("login", login.trim()).put("password", password))
                    password = ""
                    preauth = r.getString("preauth_token")
                }
            }, Modifier.fillMaxWidth()) { Text(stringResource(R.string.staff_connect)) }
        } else if (token == null) {
            OutlinedTextField(code, { code = it.filter(Char::isDigit).take(6) }, Modifier.fillMaxWidth(), singleLine = true,
                label = { Text(stringResource(R.string.totp_code)) },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number))
            Button({
                attempt {
                    token = post(api, "/api/v1/staff-auth/totp/verify", JSONObject().put("code", code), preauth)
                        .getString("access_token")
                    if (staffRole(token!!) == "Data steward") load()
                }
            }, Modifier.fillMaxWidth(), enabled = code.length == 6) { Text(stringResource(R.string.verify)) }
            TextButton({ preauth = null; code = ""; error = null }) { Text(stringResource(R.string.cancel)) }
        } else if (staffRole(token!!) == "Safety reviewer") {
            SafetyQueue(token!!)
        } else if (staffRole(token!!) in listOf("Content team", "Clinical reviewer")) {
            ContentAdmin(token!!, staffRole(token!!))
        } else {
            requests?.let { list ->
                Text(stringResource(R.string.requests), style = MaterialTheme.typography.titleMedium)
                if (list.isEmpty()) Text(stringResource(R.string.no_request))
                list.forEach { item ->
                    val id = item.getString("request_id")
                    Text(id + " · " + item.getString("received_at"))
                    OutlinedButton({ toDelete = id }) { Text(stringResource(R.string.execute_deletion)) }
                }
            }
        }
        error?.let { Text(stringResource(it), color = MaterialTheme.colorScheme.error) }
    }

    toDelete?.let { id ->
        AlertDialog(
            onDismissRequest = { toDelete = null },
            title = { Text(id) },
            text = { Text(stringResource(R.string.execute_confirm)) },
            confirmButton = {
                TextButton({
                    toDelete = null
                    attempt {
                        post(api, "/api/v1/data-requests/$id/close", JSONObject(), token)
                        load()
                    }
                }) { Text(stringResource(R.string.execute_deletion)) }
            },
            dismissButton = { TextButton({ toDelete = null }) { Text(stringResource(R.string.cancel)) } },
        )
    }
}
