<?php
require_once(__DIR__ . '/../../config.php');

require_login();
$sysctx = context_system::instance();
require_capability('moodle/webservice:createtoken', $sysctx);

$PAGE->set_context($sysctx);
$PAGE->set_url(new moodle_url('/local/quizgen_bridge/token.php'));
$PAGE->set_pagelayout('standard');
$PAGE->set_title(get_string('token_page_title', 'local_quizgen_bridge'));
$PAGE->set_heading(get_string('token_page_title', 'local_quizgen_bridge'));

$service = $DB->get_record('external_services', ['shortname' => 'quizgen_bridge'], '*', MUST_EXIST);
$tokCols = $DB->get_columns('external_tokens');

$issueToken = function () use ($DB, $USER, $service, $sysctx, $tokCols): string {
    $DB->delete_records('external_tokens', [
        'userid'            => $USER->id,
        'externalserviceid' => $service->id,
    ]);
    $value = bin2hex(random_bytes(16));
    $rec = (object)[
        'token'             => $value,
        'tokentype'         => EXTERNAL_TOKEN_PERMANENT,
        'userid'            => $USER->id,
        'externalserviceid' => $service->id,
        'contextid'         => $sysctx->id,
        'creatorid'         => $USER->id,
        'timecreated'       => time(),
    ];
    if (isset($tokCols['name'])) {
        $rec->name = 'QuizGen AI Bridge';
    }
    $DB->insert_record('external_tokens', $rec);
    return $value;
};

$action = optional_param('action', '', PARAM_ALPHA);
$regenerated = false;
if ($action === 'regenerate' && $_SERVER['REQUEST_METHOD'] === 'POST') {
    require_sesskey();
    $tokenValue = $issueToken();
    $regenerated = true;
} else {
    $tok = $DB->get_record('external_tokens', [
        'userid'            => $USER->id,
        'externalserviceid' => $service->id,
    ]);
    $tokenValue = ($tok && !empty($tok->token)) ? (string)$tok->token : $issueToken();
}

echo $OUTPUT->header();
if ($regenerated) {
    echo $OUTPUT->notification(get_string('token_regenerated', 'local_quizgen_bridge'), 'success');
}
echo html_writer::start_div('card p-4 shadow-sm', ['style' => 'max-width:680px;']);
echo html_writer::tag('h4', get_string('token_page_title', 'local_quizgen_bridge'), ['class' => 'mb-2']);
echo html_writer::tag('p', get_string('token_page_desc', 'local_quizgen_bridge'), ['class' => 'text-muted small mb-3']);
echo html_writer::start_div('input-group mb-3');
echo html_writer::empty_tag('input', [
    'type'     => 'text',
    'id'       => 'quizgen-bridge-token',
    'class'    => 'form-control font-monospace',
    'value'    => $tokenValue,
    'readonly' => 'readonly',
]);
echo html_writer::tag('button', get_string('token_copy_btn', 'local_quizgen_bridge'), [
    'type'    => 'button',
    'class'   => 'btn btn-primary',
    'onclick' => "navigator.clipboard.writeText(document.getElementById('quizgen-bridge-token').value);this.innerText='Đã sao chép';",
]);
echo html_writer::end_div();
echo html_writer::start_tag('form', [
    'method' => 'post',
    'action' => (new moodle_url('/local/quizgen_bridge/token.php'))->out(false),
]);
echo html_writer::empty_tag('input', ['type' => 'hidden', 'name' => 'sesskey', 'value' => sesskey()]);
echo html_writer::empty_tag('input', ['type' => 'hidden', 'name' => 'action', 'value' => 'regenerate']);
echo html_writer::tag('button', get_string('token_regen_btn', 'local_quizgen_bridge'), [
    'type'  => 'submit',
    'class' => 'btn btn-outline-secondary btn-sm',
]);
echo html_writer::end_tag('form');
echo html_writer::end_div();
echo $OUTPUT->footer();
