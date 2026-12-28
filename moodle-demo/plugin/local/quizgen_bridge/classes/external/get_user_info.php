<?php
namespace local_quizgen_bridge\external;

defined('MOODLE_INTERNAL') || die();

use context_course;
use core_external\external_api;
use core_external\external_function_parameters;
use core_external\external_single_structure;
use core_external\external_value;

class get_user_info extends external_api {
    public static function execute_parameters(): external_function_parameters {
        return new external_function_parameters([]);
    }

    public static function execute(): array {
        global $USER;

        self::validate_parameters(self::execute_parameters(), []);

        $courses = enrol_get_users_courses($USER->id, true, 'id, shortname, fullname, visible');
        $teachableCount = 0;
        foreach ($courses as $course) {
            $coursecontext = context_course::instance($course->id);
            if (has_capability('moodle/question:add', $coursecontext)) {
                $teachableCount++;
            }
        }

        return [
            'userid'                  => (int)$USER->id,
            'username'                => (string)$USER->username,
            'fullname'                => trim((string)fullname($USER)),
            'email'                   => (string)($USER->email ?? ''),
            'department'              => (string)($USER->department ?? ''),
            'institution'             => (string)($USER->institution ?? ''),
            'teachable_courses_count' => $teachableCount,
        ];
    }

    public static function execute_returns(): external_single_structure {
        return new external_single_structure([
            'userid'                  => new external_value(PARAM_INT, 'User ID'),
            'username'                => new external_value(PARAM_TEXT, 'Username'),
            'fullname'                => new external_value(PARAM_TEXT, 'Full name'),
            'email'                   => new external_value(PARAM_RAW_TRIMMED, 'Email address'),
            'department'              => new external_value(PARAM_TEXT, 'Department'),
            'institution'             => new external_value(PARAM_TEXT, 'Institution'),
            'teachable_courses_count' => new external_value(PARAM_INT, 'Courses with question:add capability'),
        ]);
    }
}
