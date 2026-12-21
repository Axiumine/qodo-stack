-- Qodo's own database, part 2: the database. CREATE DATABASE cannot run in a transaction or a DO block, so
-- create-qodo-db.sh runs it only when the database is missing (\gexec runs the generated statement).
-- The database name is the psql variable dbname (create-qodo-db.sh passes it; by hand: psql -v dbname=qodo).
SELECT format('CREATE DATABASE %I OWNER qodo_owner', :'dbname') WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'dbname') \gexec
