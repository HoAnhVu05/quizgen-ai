<?php
namespace local_quizgen_bridge;

defined('MOODLE_INTERNAL') || die();

global $CFG;
require_once($CFG->libdir . '/questionlib.php');

use context;
use context_course;
use stdClass;

class bank_context_helper {
    /**
     * Resolve Question Bank context (Moodle 4.x course context, or Moodle 5.x mod_qbank context).
     */
    public static function resolve_bank_context(stdClass $course): context {
        if (class_exists('\\core_question\\local\\bank\\question_bank_helper')) {
            $qbank = \core_question\local\bank\question_bank_helper::get_default_open_instance_system_type($course, true);
            if ($qbank && !empty($qbank->context)) {
                return $qbank->context;
            }
        }
        return context_course::instance($course->id);
    }

    /**
     * Ensure top and default question categories exist for the resolved bank context.
     */
    public static function ensure_default_category(context $bankcontext): stdClass {
        question_get_top_category($bankcontext->id, true);
        $cat = question_get_default_category($bankcontext->id, true);
        if (!$cat && function_exists('question_make_default_categories')) {
            $defaults = question_make_default_categories([$bankcontext]);
            if (is_array($defaults) && !empty($defaults)) {
                $cat = reset($defaults);
            }
            if (!$cat) {
                $cat = question_get_default_category($bankcontext->id, true);
            }
        }
        if (!$cat) {
            throw new \moodle_exception('cannotcreatedefaultcat', 'local_quizgen_bridge');
        }
        return $cat;
    }
}
