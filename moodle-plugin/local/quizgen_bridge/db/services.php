<?php
defined('MOODLE_INTERNAL') || die();

$functions = [
    'local_quizgen_bridge_get_courses' => [
        'classname'    => 'local_quizgen_bridge\\external\\get_courses',
        'methodname'   => 'execute',
        'description'  => 'Lấy danh sách khóa học và Question Categories mà giảng viên có quyền thêm câu hỏi.',
        'type'         => 'read',
        'capabilities' => 'moodle/question:add',
        'ajax'         => false,
    ],
    'local_quizgen_bridge_import_xml' => [
        'classname'    => 'local_quizgen_bridge\\external\\import_xml',
        'methodname'   => 'execute',
        'description'  => 'Nhận chuỗi Moodle XML từ QuizGen AI và nạp trực tiếp vào Question Bank của khóa học.',
        'type'         => 'write',
        'capabilities' => 'moodle/question:add',
        'ajax'         => false,
    ],
];

$services = [
    'QuizGen AI Bridge Service' => [
        'functions'          => [
            'local_quizgen_bridge_get_courses',
            'local_quizgen_bridge_import_xml',
        ],
        'shortname'          => 'quizgen_bridge',
        'restrictedusers'    => 0,
        'enabled'            => 1,
        'downloadfiles'      => 0,
        'uploadfiles'        => 1,
    ],
];
