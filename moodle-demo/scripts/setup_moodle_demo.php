<?php
define('CLI_SCRIPT', true);
require('/var/www/html/config.php');
require_once($CFG->libdir . '/clilib.php');
require_once($CFG->dirroot . '/course/lib.php');
require_once($CFG->dirroot . '/user/lib.php');
require_once($CFG->libdir . '/enrollib.php');
require_once($CFG->dirroot . '/webservice/lib.php');

// 1. Enable REST Web Services
set_config('enablewebservices', 1);
set_config('webserviceprotocols', 'rest');

$sysctx = context_system::instance();
$admin = $DB->get_record('user', ['username' => 'admin'], '*', MUST_EXIST);
$teacherrole = $DB->get_record('role', ['shortname' => 'editingteacher'], '*', MUST_EXIST);
$userrole = $DB->get_record('role', ['shortname' => 'user'], '*', MUST_EXIST);

// 2. Ensure sample lecturer account `giangvien`
$lecturerPasswordGenerated = false;
$lecturerPass = trim((string)getenv('MOODLE_LECTURER_PASSWORD'));
$lecturer = $DB->get_record('user', ['username' => 'giangvien', 'deleted' => 0]);
if (!$lecturer) {
    if ($lecturerPass === '') {
        $lecturerPass = bin2hex(random_bytes(8)) . 'Aa1!';
        $lecturerPasswordGenerated = true;
    }
    $newuser = (object)[
        'auth'        => 'manual',
        'confirmed'   => 1,
        'mnethostid'  => $CFG->mnet_localhost_id,
        'username'    => 'giangvien',
        'password'    => $lecturerPass,
        'firstname'   => 'TS. Nguyễn',
        'lastname'    => 'Minh Anh',
        'email'       => 'giangvien@ut.edu.vn',
        'city'        => 'TP. Hồ Chí Minh',
        'country'     => 'VN',
        'lang'        => 'vi',
        'timecreated' => time(),
        'timemodified'=> time(),
    ];
    $lecturerId = user_create_user($newuser, true, false);
    $lecturer = $DB->get_record('user', ['id' => $lecturerId], '*', MUST_EXIST);
} elseif ($lecturerPass !== '') {
    update_internal_user_password($lecturer, $lecturerPass);
}

// 3. Create sample UTH courses & enrol both admin + giangvien as editingteacher
$samplecourses = [
    ['shortname' => 'UTH-WEB',  'fullname' => 'Lập trình Web (UTH Courses)'],
    ['shortname' => 'UTH-AI',   'fullname' => 'Trí tuệ nhân tạo (UTH Courses)'],
    ['shortname' => 'UTH-CTDL', 'fullname' => 'Cấu trúc dữ liệu & Giải thuật (UTH Courses)'],
];

$createdids = [];
foreach ($samplecourses as $sc) {
    $course = $DB->get_record('course', ['shortname' => $sc['shortname']]);
    if (!$course) {
        $course = create_course((object)[
            'category'  => 1,
            'shortname' => $sc['shortname'],
            'fullname'  => $sc['fullname'],
            'visible'   => 1,
        ]);
    }
    enrol_try_internal_enrol($course->id, $admin->id, $teacherrole->id);
    enrol_try_internal_enrol($course->id, $lecturer->id, $teacherrole->id);
    $createdids[] = (int)$course->id;
}

// 4. Grant createtoken capability & configure quizgen_bridge service
assign_capability('moodle/webservice:createtoken', CAP_ALLOW, $userrole->id, $sysctx->id, true);
assign_capability('moodle/webservice:createtoken', CAP_ALLOW, $teacherrole->id, $sysctx->id, true);

$service = $DB->get_record('external_services', ['shortname' => 'quizgen_bridge'], '*', MUST_EXIST);
$service->enabled = 1;
$service->restrictedusers = 0;
$DB->update_record('external_services', $service);

$tokCols = $DB->get_columns('external_tokens');
$ensureToken = function (int $userid) use ($DB, $service, $sysctx, $tokCols): string {
    $tok = $DB->get_record('external_tokens', [
        'userid'            => $userid,
        'externalserviceid' => $service->id,
    ]);
    if ($tok && !empty($tok->token)) {
        return (string)$tok->token;
    }
    $value = bin2hex(random_bytes(16));
    $rec = (object)[
        'token'             => $value,
        'tokentype'         => EXTERNAL_TOKEN_PERMANENT,
        'userid'            => $userid,
        'externalserviceid' => $service->id,
        'contextid'         => $sysctx->id,
        'creatorid'         => $userid,
        'timecreated'       => time(),
    ];
    if (isset($tokCols['name'])) {
        $rec->name = 'QuizGen AI Bridge';
    }
    $DB->insert_record('external_tokens', $rec);
    return $value;
};

$adminToken = $ensureToken((int)$admin->id);
$lecturerToken = $ensureToken((int)$lecturer->id);

// 5. UTH Courses look-and-feel, forced login & Vietnamese language pack
set_config('forcelogin', 1);
$site = $DB->get_record('course', ['id' => SITEID]);
if ($site) {
    $site->fullname = 'Hệ thống đào tạo trực tuyến';
    $site->shortname = 'UTH Courses';
    $DB->update_record('course', $site);
}
set_config(
    'additionalhtmlfooter',
    '<div style="text-align:center;font-size:12px;color:#475569;padding:12px 0;">Bản quyền thuộc về Trung tâm Thông tin - Thư viện</div>'
);

$activeLang = 'en';
$viLangDir = $CFG->dataroot . '/lang/vi';
if (!is_dir($viLangDir)) {
    @mkdir($CFG->dataroot . '/lang', 0775, true);
    $zipPath = $CFG->tempdir . '/vi_langpack.zip';
    $ctx = stream_context_create(['http' => ['timeout' => 15], 'https' => ['timeout' => 15]]);
    $zipBytes = @file_get_contents('https://download.moodle.org/download.php/direct/langpack/4.5/vi.zip', false, $ctx);
    if ($zipBytes !== false && strlen($zipBytes) > 1000 && class_exists('ZipArchive')) {
        file_put_contents($zipPath, $zipBytes);
        $zip = new ZipArchive();
        if ($zip->open($zipPath) === true) {
            $zip->extractTo($CFG->dataroot . '/lang');
            $zip->close();
        }
        @unlink($zipPath);
    }
}
if (is_dir($viLangDir)) {
    set_config('lang', 'vi');
    $lecturer->lang = 'vi';
    $DB->update_record('user', $lecturer);
    $activeLang = 'vi';
    echo "[lang] Activated Vietnamese language pack (vi).\n";
} else {
    set_config('lang', 'en');
    $lecturer->lang = 'en';
    $DB->update_record('user', $lecturer);
    echo "[lang] Vietnamese language pack unavailable; falling back to English (en).\n";
}

set_config(
    'additionalhtmlhead',
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    . '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    . '<link href="https://fonts.googleapis.com/css2?family=Nunito:wght@400;600;700;800&display=swap" rel="stylesheet">'
);

$scssPre = "\$primary: #018486;\n\$link-color: #018486;\n";

$customScss = <<<'SCSS'
:root { --primary: #018486; }
body { font-family: 'Nunito', system-ui, -apple-system, sans-serif; color: #3B2A56; }
body::before {
  content: "";
  position: fixed;
  top: 0; left: 0; right: 0;
  height: 16px;
  background: #1EA69A;
  z-index: 1050;
}
.navbar.fixed-top {
  top: 16px;
  background: #FFFFFF !important;
  box-shadow: 0 2px 10px rgba(41, 99, 112, 0.06);
  border-bottom: 1px solid #e2ecee;
}
#page-wrapper, #page { padding-top: 16px; }
h1, h2, h3, .navbar-brand { color: #3B2A56; font-weight: 800; }
.btn-primary { background-color: #018486; border-color: #018486; }
.btn-primary:hover { background-color: #016c6e; border-color: #016c6e; }
body#page-login-index {
  background: linear-gradient(135deg, #dff4f3 0%, #eef9f8 45%, #c5e8e6 100%);
  min-height: 100vh;
}
body#page-login-index .login-wrapper {
  justify-content: flex-end !important;
  padding-right: clamp(1rem, 8vw, 7rem);
}
body#page-login-index .login-container {
  max-width: 500px;
  width: 100%;
  background: #FFFFFF;
  border-radius: 8px;
  box-shadow: 0 18px 45px rgba(1, 132, 134, 0.14);
  padding: 2rem;
}
body#page-login-index .login-heading::before {
  content: "Đăng nhập vào Elearning";
  display: block;
  font-size: 1.45rem;
  font-weight: 800;
  color: #3B2A56;
  margin-bottom: 0.75rem;
}
body#page-login-index .login-heading { font-size: 0; }
SCSS;

set_config('brandcolor', '#018486', 'theme_boost');
set_config('scsspre', $scssPre, 'theme_boost');
set_config('scss', $customScss, 'theme_boost');
purge_all_caches();

$out = [
    'wwwroot'           => $CFG->wwwroot,
    'lang'              => $activeLang,
    'lecturer_username' => 'giangvien',
    'lecturer_email'    => 'giangvien@ut.edu.vn',
    'lecturer_token'    => $lecturerToken,
    'admin_token'       => $adminToken,
    'course_ids'        => $createdids,
];
if ($lecturerPasswordGenerated) {
    $out['generated_lecturer_password'] = $lecturerPass;
}
echo json_encode($out, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT) . "\n";
