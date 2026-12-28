<?php
defined('MOODLE_INTERNAL') || die();

$functions = [
    'local_quizgen_bridge_get_user_info' => [
        'classname'    => 'local_quizgen_bridge\\external\\get_user_info',
        'description'  => 'Trả thông tin người dùng hiện tại và số lượng khóa học có quyền thêm câu hỏi (teachable_courses_count).',
        'type'         => 'read',
        'capabilities' => '',
        'ajax'         => false,
    ],
    'local_quizgen_bridge_get_courses' => [
        'classname'    => 'local_quizgen_bridge\\external\\get_courses',
        'description'  => 'Lấy danh sách khóa học và Question Categories mà giảng viên có quyền thêm câu hỏi.',
        'type'         => 'read',
        'capabilities' => 'moodle/question:add',
        'ajax'         => false,
    ],
    'local_quizgen_bridge_import_xml' => [
        'classname'    => 'local_quizgen_bridge\\external\\import_xml',
        'description'  => 'Nhận Moodle XML (Base64 UTF-8) từ QuizGen AI và nạp trực tiếp vào Question Bank qua qformat_xml.',
        'type'         => 'write',
        'capabilities' => 'moodle/question:add',
        'ajax'         => false,
    ],
];

$services = [
    'QuizGen AI Bridge Service' => [
        'functions'       => [
            'local_quizgen_bridge_get_user_info',
            'local_quizgen_bridge_get_courses',
            'local_quizgen_bridge_import_xml',
        ],
        'shortname'       => 'quizgen_bridge',
        'restrictedusers' => 0,
        'enabled'         => 1,
        'downloadfiles'   => 0,
        'uploadfiles'     => 1,
    ],
];
