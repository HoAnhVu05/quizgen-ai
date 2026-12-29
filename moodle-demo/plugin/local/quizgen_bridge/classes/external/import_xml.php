<?php
namespace local_quizgen_bridge\external;

defined('MOODLE_INTERNAL') || die();

global $CFG;
require_once($CFG->libdir . '/questionlib.php');
require_once($CFG->dirroot . '/question/format.php');
require_once($CFG->dirroot . '/question/format/xml/format.php');
require_once(__DIR__ . '/../bank_context_helper.php');

use context_course;
use core_external\external_api;
use core_external\external_function_parameters;
use core_external\external_single_structure;
use core_external\external_value;
use local_quizgen_bridge\bank_context_helper;
use moodle_exception;
use qformat_xml;

class import_xml extends external_api {
    private const MAX_XML_BYTES = 20971520; // 20 MB

    public static function execute_parameters(): external_function_parameters {
        return new external_function_parameters([
            'courseid'    => new external_value(PARAM_INT, 'Target Moodle course ID'),
            'categoryid'  => new external_value(PARAM_INT, 'Target question category ID (0 = default)', VALUE_DEFAULT, 0),
            'xml_base64'  => new external_value(PARAM_RAW, 'Base64-encoded Moodle Question XML UTF-8', VALUE_DEFAULT, ''),
            'xml_content' => new external_value(PARAM_RAW, 'Optional raw Moodle Question XML UTF-8', VALUE_DEFAULT, ''),
        ]);
    }

    public static function execute(
        int $courseid,
        int $categoryid = 0,
        string $xml_base64 = '',
        string $xml_content = ''
    ): array {
        global $DB;

        $params = self::validate_parameters(self::execute_parameters(), [
            'courseid'    => $courseid,
            'categoryid'  => $categoryid,
            'xml_base64'  => $xml_base64,
            'xml_content' => $xml_content,
        ]);

        $course = $DB->get_record('course', ['id' => $params['courseid']], '*', MUST_EXIST);
        $coursecontext = context_course::instance($course->id);
        self::validate_context($coursecontext);
        require_capability('moodle/question:add', $coursecontext);

        $decodedxml = '';
        $b64 = trim((string)$params['xml_base64']);
        if ($b64 !== '') {
            if (strlen($b64) > (int)(self::MAX_XML_BYTES * 1.4)) {
                throw new moodle_exception('xmltoolarge', 'local_quizgen_bridge', '', null, 'Encoded XML payload exceeds 20 MB limit.');
            }
            $raw = base64_decode($b64, true);
            if ($raw === false) {
                throw new moodle_exception('invalidbase64', 'local_quizgen_bridge', '', null, 'Invalid Base64 XML payload.');
            }
            $decodedxml = $raw;
        } else {
            $decodedxml = (string)$params['xml_content'];
        }

        $xmlbytes = strlen($decodedxml);
        if ($xmlbytes === 0 || trim($decodedxml) === '') {
            throw new moodle_exception('invalidxml', 'local_quizgen_bridge', '', null, 'XML content is empty.');
        }
        if ($xmlbytes > self::MAX_XML_BYTES) {
            throw new moodle_exception('xmltoolarge', 'local_quizgen_bridge', '', null, 'XML content exceeds 20 MB limit.');
        }
        // XXE protection: reject DTD/ENTITY declarations before XML parsing.
        if (preg_match('/<!(?:DOCTYPE|ENTITY)\b/i', $decodedxml)) {
            throw new moodle_exception('unsafe_xml', 'local_quizgen_bridge', '', null, 'DOCTYPE and ENTITY declarations are disallowed.');
        }

        $bankcontext = bank_context_helper::resolve_bank_context($course);
        $category = null;
        if ((int)$params['categoryid'] > 0) {
            $category = $DB->get_record('question_categories', [
                'id'        => (int)$params['categoryid'],
                'contextid' => $bankcontext->id,
            ]);
        }
        if (!$category) {
            $category = bank_context_helper::ensure_default_category($bankcontext);
        }

        $reqdir = make_request_directory();
        $tmpfile = $reqdir . '/quizgen_import_' . uniqid('', true) . '.xml';
        file_put_contents($tmpfile, $decodedxml);

        try {
            $qformat = new qformat_xml();
            $qformat->setCategory($category);
            $qformat->setContexts([$bankcontext]);
            $qformat->setCourse($course);
            $qformat->setFilename($tmpfile);
            $qformat->setRealfilename('quizgen_import.xml');
            $qformat->setMatchgrades('nearest');
            $qformat->setCatfromfile((int)$params['categoryid'] <= 0);
            $qformat->setContextfromfile(false);
            $qformat->setStoponerror(true);

            ob_start();
            $ok = $qformat->importprocess();
            $outputlog = trim(strip_tags((string)ob_get_clean()));

            if (!$ok) {
                throw new moodle_exception('importfailed', 'local_quizgen_bridge', '', null, $outputlog ?: 'Moodle XML import failed.');
            }

            $importedids = isset($qformat->questionids) && is_array($qformat->questionids)
                ? array_values(array_map('intval', $qformat->questionids))
                : [];

            return [
                'success'        => true,
                'course_id'      => (int)$course->id,
                'category_id'    => (int)$category->id,
                'imported_count' => count($importedids),
                'question_ids'   => implode(',', $importedids),
                'message'        => 'Imported successfully into Moodle Question Bank.',
            ];
        } finally {
            if (file_exists($tmpfile)) {
                @unlink($tmpfile);
            }
        }
    }

    public static function execute_returns(): external_single_structure {
        return new external_single_structure([
            'success'        => new external_value(PARAM_BOOL, 'Whether import succeeded'),
            'course_id'      => new external_value(PARAM_INT, 'Course ID'),
            'category_id'    => new external_value(PARAM_INT, 'Target category ID'),
            'imported_count' => new external_value(PARAM_INT, 'Number of imported questions'),
            'question_ids'   => new external_value(PARAM_TEXT, 'Comma-separated imported question IDs'),
            'message'        => new external_value(PARAM_TEXT, 'Status message'),
        ]);
    }
}
