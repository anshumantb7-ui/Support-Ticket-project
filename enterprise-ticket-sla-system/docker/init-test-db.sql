SELECT 'CREATE DATABASE ticket_sla_test'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'ticket_sla_test')\gexec
