-- 업무 · 벡터 DB. 테이블은 D-07 (sql/) 에서 만든다. 여기서는 DB 와 확장만.
CREATE DATABASE pyeon;
\connect pyeon
CREATE EXTENSION IF NOT EXISTS vector;
