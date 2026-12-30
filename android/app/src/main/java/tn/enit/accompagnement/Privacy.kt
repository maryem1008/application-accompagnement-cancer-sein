package tn.enit.accompagnement

import android.app.Activity
import android.content.Context
import android.content.res.Configuration
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.util.Locale

/** Applies the language chosen in the app; without a choice the phone language is kept. */
fun localized(base: Context): Context {
    val tag = base.getSharedPreferences("settings", Context.MODE_PRIVATE).getString("language", null) ?: return base
    val config = Configuration(base.resources.configuration)
    config.setLocale(Locale.forLanguageTag(tag))
    return base.createConfigurationContext(config)
}

@Composable
fun LanguageSwitch() {
    val context = LocalContext.current
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        listOf("fr" to "Français", "ar" to "العربية").forEach { (tag, name) ->
            TextButton({
                context.getSharedPreferences("settings", Context.MODE_PRIVATE).edit().putString("language", tag).commit()
                (context as? Activity)?.recreate()
            }) { Text(name) }
        }
    }
}

@Composable
fun Privacy() {
    val api = stringResource(R.string.api_url)
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var age by remember { mutableStateOf("") }
    var governorate by remember { mutableStateOf("") }
    var language by remember { mutableStateOf("") }
    var deletion by remember { mutableStateOf("") }
    var confirm by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<Int?>(null) }

    fun attempt(block: suspend () -> Unit) {
        message = null
        scope.launch {
            try {
                block()
            } catch (e: Exception) {
                message = if (e is ApiError) R.string.error_server else R.string.error_network
            }
        }
    }

    LaunchedEffect(Unit) {
        attempt {
            val p = JSONObject(send("GET", api, "/api/v1/profile", null, Session.token))
            age = p.getString("age_band")
            governorate = p.getString("governorate")
            language = p.getString("preferred_language")
            deletion = JSONObject(send("GET", api, "/api/v1/me/deletion", null, Session.token)).getString("status")
        }
    }

    val save = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        if (uri != null) attempt {
            val json = JSONObject(send("GET", api, "/api/v1/me/export", null, Session.token)).toString(2)
            context.contentResolver.openOutputStream(uri)!!.use { it.write(json.toByteArray(Charsets.UTF_8)) }
            message = R.string.exported
        }
    }

    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (age.isNotEmpty()) {
            Text(stringResource(R.string.my_profile), style = MaterialTheme.typography.titleLarge)
            Choice(R.string.age_band, ageBands.map { it to it }, age) { age = it }
            Choice(R.string.governorate, governorates, governorate) { governorate = it }
            Choice(R.string.language, languages.map { it to it }, language) { language = it }
            Button({
                attempt {
                    send("PATCH", api, "/api/v1/profile", JSONObject().put("age_band", age)
                        .put("governorate", governorate).put("preferred_language", language), Session.token)
                    message = R.string.saved
                }
            }, Modifier.fillMaxWidth()) { Text(stringResource(R.string.save)) }
        }
        OutlinedButton({ save.launch("mes-donnees.json") }, Modifier.fillMaxWidth()) { Text(stringResource(R.string.export_data)) }
        if (deletion == "Open") Text(stringResource(R.string.deletion_pending))
        else if (deletion.isNotEmpty()) OutlinedButton({ confirm = true }, Modifier.fillMaxWidth()) {
            Text(stringResource(R.string.delete_account), color = MaterialTheme.colorScheme.error)
        }
        message?.let { Text(stringResource(it)) }
        LanguageSwitch()
    }

    if (confirm) AlertDialog(
        onDismissRequest = { confirm = false },
        title = { Text(stringResource(R.string.delete_account)) },
        text = { Text(stringResource(R.string.delete_confirm)) },
        confirmButton = {
            TextButton({
                confirm = false
                attempt { deletion = post(api, "/api/v1/me/deletion", JSONObject(), Session.token).getString("status") }
            }) { Text(stringResource(R.string.delete_account)) }
        },
        dismissButton = { TextButton({ confirm = false }) { Text(stringResource(R.string.cancel)) } },
    )
}
