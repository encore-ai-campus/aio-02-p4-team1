-- dev 전용 테스트 세션 (D-08 · R-N8N 3.1). prod 에서는 실행하지 않는다 — 운영 DB 에 이 행이 있으면 안 된다
-- debug 라우터 chat · history 와 D-10 소유권 확인이 이 세션으로 재현된다
INSERT INTO qna_session (session_id, discord_user_id, guild_id, channel_id)
VALUES ('debug-thread-001', 'test-user-1', 'debug-guild', 'debug-qna'),
       ('debug-thread-002', 'test-user-2', 'debug-guild', 'debug-qna')
ON CONFLICT (session_id) DO NOTHING;

-- D-10 소유권 차단 확인용 대화 이력 (dev 전용). 질문자(asked_by)가 소유자다.
-- debug-thread-001 에는 test-user-2 가 남긴 질문이 하나 섞여 있다 — 스레드가 아니라 질문자로 소유를 가르는지 보기 위해서다
INSERT INTO qna_turn (session_id, request_id, turn_no, asked_by, question, answer, route, generation, created_at)
VALUES ('debug-thread-001', 'debug-req-0001', 1, 'test-user-1', '흰우유 지금 재고 몇 개야?', '(dev 시드 답변)', 'db', 'ok', '2026-12-01 10:00+09'),
       ('debug-thread-001', 'debug-req-0002', 2, 'test-user-2', '[피해자] 삼각김밥 언제 들어와?', '(dev 시드 답변)', 'db', 'ok', '2026-12-01 10:05+09'),
       ('debug-thread-001', 'debug-req-0003', 3, 'test-user-1', '입고가 덜 들어오면 어떻게 처리해야 해?', '(dev 시드 답변)', 'rag', 'ok', '2026-12-01 10:10+09'),
       ('debug-thread-002', 'debug-req-0004', 1, 'test-user-2', '[피해자] 폐기 등록은 어떻게 해?', '(dev 시드 답변)', 'rag', 'ok', '2026-12-02 09:00+09'),
       ('debug-thread-002', 'debug-req-0005', 2, 'test-user-2', '[피해자] 도시락 최소 발주량 기준이 몇 개야?', '(dev 시드 답변)', 'compound', 'ok', '2026-12-02 09:05+09')
ON CONFLICT (request_id) DO NOTHING;
UPDATE qna_session s SET turn_count = (SELECT count(*) FROM qna_turn t WHERE t.session_id = s.session_id)
WHERE s.session_id IN ('debug-thread-001', 'debug-thread-002');
