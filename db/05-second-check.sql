-- Qodo's own database, part 5: the columns of the second check (docs/second-check.md). Connected to the database qodo as an admin;
-- safe to run on an existing database and safe to run again. The grants on the table cover new columns.
-- Only the rows of a review that the check looked at have them: numbers and fixed words, never the text of a comment.
\set ON_ERROR_STOP on

ALTER TABLE dispatcher.request_log
    ADD COLUMN IF NOT EXISTS second_check_mode         text,       -- measure or on
    ADD COLUMN IF NOT EXISTS second_check_result       text,       -- ran, skipped (no comment) or failed
    ADD COLUMN IF NOT EXISTS second_check_reason       text,       -- why it was not run
    ADD COLUMN IF NOT EXISTS second_check_ms           integer,    -- time it added (part of ran_ms)
    ADD COLUMN IF NOT EXISTS comments_before           integer,
    ADD COLUMN IF NOT EXISTS comments_kept             integer,
    ADD COLUMN IF NOT EXISTS comments_removed          integer,    -- disproved (in mode measure they are not taken out)
    ADD COLUMN IF NOT EXISTS checker_prompt_tokens     integer,
    ADD COLUMN IF NOT EXISTS checker_completion_tokens integer;
