package tn.enit.accompagnement

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp

private val Colors = lightColorScheme(
    primary = Color(0xFFA54875), onPrimary = Color.White,
    background = Color(0xFFFFF7FA), onBackground = Color(0xFF3D2A33),
    surface = Color.White, onSurface = Color(0xFF3D2A33),
    error = Color(0xFFB3261E),
)

class MainActivity : ComponentActivity() {
    override fun attachBaseContext(newBase: android.content.Context) = super.attachBaseContext(localized(newBase))

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { MaterialTheme(colorScheme = Colors) { App() } }
    }
}

private enum class Step { WELCOME, AGE, BLOCKED, SERVICE, SERVICE_REFUSED, HEALTH, SURVEY, SUMMARY, REGISTER, LOGIN, HOME, DATA, LIBRARY, DIRECTORY, HEALTH_SPACE, COMPANION, STAFF }

@Composable
private fun App() {
    var step by rememberSaveable { mutableStateOf(Step.WELCOME) }
    var healthAccepted by rememberSaveable { mutableStateOf(false) }
    var surveyAccepted by rememberSaveable { mutableStateOf(false) }
    var libraryQuery by rememberSaveable { mutableStateOf("") }
    LaunchedEffect(Session.token, step) {
        if (Session.token != null && (step == Step.REGISTER || step == Step.LOGIN)) step = Step.HOME
        if (Session.token == null && (step == Step.HOME || step == Step.DATA || step == Step.LIBRARY || step == Step.DIRECTORY || step == Step.HEALTH_SPACE || step == Step.COMPANION)) step = Step.WELCOME
    }
    BackHandler(enabled = step != Step.WELCOME && step != Step.HOME) {
        step = when (step) {
            Step.WELCOME, Step.AGE -> Step.WELCOME
            Step.BLOCKED, Step.SERVICE -> Step.AGE
            Step.SERVICE_REFUSED, Step.HEALTH -> Step.SERVICE
            Step.SURVEY -> Step.HEALTH
            Step.SUMMARY -> Step.SURVEY
            Step.REGISTER -> Step.SUMMARY
            Step.LOGIN, Step.HOME, Step.STAFF -> Step.WELCOME
            Step.DATA, Step.LIBRARY, Step.DIRECTORY, Step.HEALTH_SPACE, Step.COMPANION -> Step.HOME
        }
    }
    val gradient = Brush.verticalGradient(listOf(Color(0xFFFFF1F7), Color(0xFFE9E0FF)))
    Surface(Modifier.fillMaxSize()) {
        Column(
            Modifier.fillMaxSize().background(gradient).safeDrawingPadding()
                .verticalScroll(rememberScrollState()).padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp, Alignment.CenterVertically),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            when (step) {
                Step.WELCOME -> {
                    Message(R.string.welcome)
                    Message(R.string.limits)
                    LanguageSwitch()
                    TextButton({ step = Step.STAFF }) { Text(stringResource(R.string.staff_space)) }
                    Action(R.string.start) { step = Step.AGE }
                    TextButton({ step = Step.LOGIN }) { Text(stringResource(R.string.have_account)) }
                }
                Step.AGE -> {
                    Message(R.string.age_question)
                    Action(R.string.yes) { step = Step.SERVICE }
                    Action(R.string.no) { step = Step.BLOCKED }
                }
                Step.BLOCKED -> {
                    Message(R.string.blocked)
                    Action(R.string.back) { step = Step.WELCOME }
                }
                Step.SERVICE -> Consent(R.string.service_title, R.string.service_text,
                    onAccept = { step = Step.HEALTH },
                    onRefuse = { step = Step.SERVICE_REFUSED })
                Step.SERVICE_REFUSED -> {
                    Message(R.string.service_refused)
                    Action(R.string.back) { step = Step.WELCOME }
                }
                Step.HEALTH -> Consent(R.string.health_title, R.string.health_text,
                    onAccept = { healthAccepted = true; step = Step.SURVEY },
                    onRefuse = { healthAccepted = false; step = Step.SURVEY })
                Step.SURVEY -> Consent(R.string.survey_title, R.string.survey_text,
                    onAccept = { surveyAccepted = true; step = Step.SUMMARY },
                    onRefuse = { surveyAccepted = false; step = Step.SUMMARY })
                Step.SUMMARY -> {
                    Message(R.string.summary_title)
                    Body(stringResource(R.string.health_title) + " : " + stringResource(if (healthAccepted) R.string.accepted else R.string.refused))
                    Body(stringResource(R.string.survey_title) + " : " + stringResource(if (surveyAccepted) R.string.accepted else R.string.refused))
                    Action(R.string.create_account) { step = Step.REGISTER }
                    Action(R.string.back) { step = Step.WELCOME }
                }
                Step.REGISTER -> Registration(healthAccepted, surveyAccepted)
                Step.LOGIN -> Login()
                Step.HOME -> {
                    CompanionSync()
                    Message(R.string.home_title)
                    Action(R.string.companion) { step = Step.COMPANION }
                    if (healthAllowed()) Action(R.string.health_space) { step = Step.HEALTH_SPACE }
                    Action(R.string.library) { libraryQuery = ""; step = Step.LIBRARY }
                    Action(R.string.directory) { step = Step.DIRECTORY }
                    Action(R.string.my_data) { step = Step.DATA }
                    Action(R.string.logout) { Session.token = null }
                }
                Step.LIBRARY -> {
                    Library(libraryQuery)
                    Action(R.string.home_back) { step = Step.HOME }
                }
                Step.HEALTH_SPACE -> {
                    Health(onFertility = { libraryQuery = "Fertilité"; step = Step.LIBRARY })
                    Action(R.string.home_back) { step = Step.HOME }
                }
                Step.COMPANION -> {
                    Companion(onDirectory = { step = Step.DIRECTORY })
                    Action(R.string.home_back) { step = Step.HOME }
                }
                Step.STAFF -> {
                    Backoffice()
                    Action(R.string.back) { step = Step.WELCOME }
                }
                Step.DIRECTORY -> {
                    Directory()
                    Action(R.string.home_back) { step = Step.HOME }
                }
                Step.DATA -> {
                    MyData()
                    Privacy()
                    Action(R.string.home_back) { step = Step.HOME }
                }
            }
        }
    }
}

@Composable
private fun Message(id: Int) =
    Text(stringResource(id), style = MaterialTheme.typography.titleLarge, textAlign = TextAlign.Center)

@Composable
private fun Action(id: Int, onClick: () -> Unit) =
    Button(onClick, Modifier.fillMaxWidth().heightIn(min = 52.dp)) { Text(stringResource(id)) }

@Composable
private fun Consent(title: Int, text: Int, onAccept: () -> Unit, onRefuse: () -> Unit) {
    Message(title)
    Body(stringResource(text))
    Body(stringResource(R.string.consent_version))
    Action(R.string.accept, onAccept)
    OutlinedButton(onRefuse, Modifier.fillMaxWidth().heightIn(min = 52.dp)) { Text(stringResource(R.string.refuse)) }
}

@Composable
private fun Body(text: String) =
    Text(text, style = MaterialTheme.typography.bodyLarge, textAlign = TextAlign.Center)
