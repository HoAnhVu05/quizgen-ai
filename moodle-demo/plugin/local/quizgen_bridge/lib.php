<?php
defined('MOODLE_INTERNAL') || die();

/**
 * Add "Mã kết nối QuizGen AI" link inside User Preferences navigation.
 */
function local_quizgen_bridge_extend_navigation_user_settings(
    navigation_node $parentnode,
    stdClass $user,
    context_user $context,
    stdClass $course,
    context_course $coursecontext
): void {
    global $USER;
    if ((int)$user->id !== (int)$USER->id) {
        return;
    }
    $sysctx = context_system::instance();
    if (!has_capability('moodle/webservice:createtoken', $sysctx)) {
        return;
    }
    $url = new moodle_url('/local/quizgen_bridge/token.php');
    $node = navigation_node::create(
        get_string('token_nav_label', 'local_quizgen_bridge'),
        $url,
        navigation_node::TYPE_SETTING,
        null,
        'local_quizgen_bridge_token',
        new pix_icon('i/key', '')
    );
    $parentnode->add_node($node);
}
