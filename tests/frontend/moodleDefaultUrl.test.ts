import { describe, expect, it } from 'vitest';
import { resolveDefaultMoodleUrl } from '../../src/components/questionbank/MoodlePushModal';

describe('resolveDefaultMoodleUrl', () => {
  it('prefills local Moodle URL on localhost and 127.0.0.1', () => {
    expect(resolveDefaultMoodleUrl('localhost')).toBe('http://localhost:8088');
    expect(resolveDefaultMoodleUrl('127.0.0.1')).toBe('http://localhost:8088');
    expect(resolveDefaultMoodleUrl('LOCALHOST')).toBe('http://localhost:8088');
  });

  it('defaults to empty string on production or custom domains', () => {
    expect(resolveDefaultMoodleUrl('quizgenai.hoanhvu.id.vn')).toBe('');
    expect(resolveDefaultMoodleUrl('courses.ut.edu.vn')).toBe('');
    expect(resolveDefaultMoodleUrl('')).toBe('');
  });
});
