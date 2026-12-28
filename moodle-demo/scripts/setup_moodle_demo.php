<?php
define('CLI_SCRIPT', true);
require('/var/www/html/config.php');
require_once($CFG->libdir . '/clilib.php');
require_once($CFG->dirroot . '/course/lib.php');
require_once($CFG->libdir . '/enrollib.php');
require_once($CFG->dirroot . '/webservice/lib.php');

set_config('enablewebservices', 1);
set_config('webserviceprotocols', 'rest');

$admin = $DB->get_record('user', ['username' => 'admin'], '*', MUST_EXIST);
$teacherrole = $DB->get_record('role', ['shortname' => 'editingteacher'], '*', MUST_EXIST);

$samplecourses = [
    ['shortname' => 'UTH-WEB', 'fullname' => 'Lập trình Web (UTH Courses)'],
    ['shortname' => 'UTH-AI',  'fullname' => 'Trí tuệ nhân tạo (UTH Courses)'],
];

$createdids = [];
foreach ($samplecourses as $sc) {
    $course = $DB->get_record('course', ['shortname' => $sc['shortname']]);
    if (!$course) {
        $data = (object)[
            'category'  => 1,
            'shortname' => $sc['shortname'],
            'fullname'  => $sc['fullname'],
            'visible'   => 1,
        ];
        $course = create_course($data);
    }
    enrol_try_internal_enrol($course->id, $admin->id, $teacherrole->id);
    $createdids[] = (int)$course->id;
}

$service = $DB->get_record('external_services', ['shortname' => 'quizgen_bridge'], '*', MUST_EXIST);
$tokenrec = $DB->get_record('external_tokens', [
    'userid'            => $admin->id,
    'externalserviceid' => $service->id,
]);
if (!$tokenrec) {
    $token = md5(uniqid((string)mt_rand(), true));
    $rec = (object)[
        'token'             => $token,
        'tokentype'         => EXTERNAL_TOKEN_PERMANENT,
        'userid'            => $admin->id,
        'externalserviceid' => $service->id,
        'contextid'         => context_system::instance()->id,
        'creatorid'         => $admin->id,
        'timecreated'       => time(),
    ];
    $DB->insert_record('external_tokens', $rec);
} else {
    $token = $tokenrec->token;
}

echo json_encode([
    'wwwroot'    => $CFG->wwwroot,
    'token'      => $token,
    'course_ids' => $createdids,
], JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT) . "\n";
