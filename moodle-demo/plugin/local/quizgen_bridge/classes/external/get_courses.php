<?php
namespace local_quizgen_bridge\external;

defined('MOODLE_INTERNAL') || die();

global $CFG;
require_once($CFG->libdir . '/questionlib.php');
require_once(__DIR__ . '/../bank_context_helper.php');

use context_course;
use core_external\external_api;
use core_external\external_function_parameters;
use core_external\external_multiple_structure;
use core_external\external_single_structure;
use core_external\external_value;
use local_quizgen_bridge\bank_context_helper;

class get_courses extends external_api {
    public static function execute_parameters(): external_function_parameters {
        return new external_function_parameters([]);
    }

    public static function execute(): array {
        global $DB, $USER;

        self::validate_parameters(self::execute_parameters(), []);

        $courses = enrol_get_users_courses($USER->id, true, 'id, shortname, fullname, visible');
        $result = [];

        foreach ($courses as $course) {
            $coursecontext = context_course::instance($course->id);
            if (!has_capability('moodle/question:add', $coursecontext)) {
                continue;
            }

            $bankcontext = bank_context_helper::resolve_bank_context($course);
            $categories = $DB->get_records(
                'question_categories',
                ['contextid' => $bankcontext->id],
                'sortorder ASC, id ASC',
                'id, name, parent'
            );

            if (empty($categories)) {
                bank_context_helper::ensure_default_category($bankcontext);
                $categories = $DB->get_records(
                    'question_categories',
                    ['contextid' => $bankcontext->id],
                    'sortorder ASC, id ASC',
                    'id, name, parent'
                );
            }

            $catlist = [];
            foreach ($categories as $cat) {
                if ((int)$cat->parent === 0 && strtolower((string)$cat->name) === 'top') {
                    continue;
                }
                $catlist[] = [
                    'id'   => (int)$cat->id,
                    'name' => (string)$cat->name,
                ];
            }

            $result[] = [
                'id'         => (int)$course->id,
                'shortname'  => (string)$course->shortname,
                'fullname'   => (string)$course->fullname,
                'categories' => $catlist,
            ];
        }

        return $result;
    }

    public static function execute_returns(): external_multiple_structure {
        return new external_multiple_structure(
            new external_single_structure([
                'id'         => new external_value(PARAM_INT, 'Course ID'),
                'shortname'  => new external_value(PARAM_TEXT, 'Course shortname'),
                'fullname'   => new external_value(PARAM_TEXT, 'Course fullname'),
                'categories' => new external_multiple_structure(
                    new external_single_structure([
                        'id'   => new external_value(PARAM_INT, 'Question category ID'),
                        'name' => new external_value(PARAM_TEXT, 'Question category name'),
                    ])
                ),
            ])
        );
    }
}
