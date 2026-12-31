-- Seed: Users (one per role)
-- Password hash is bcrypt of 'DataTrust2025!' for all users (test only)

INSERT INTO users (email, name, role, password_hash) VALUES
('admin@datatrust.local',    'Kushal Chunduru',   'admin',    '$2b$12$LJ3m5ZQOHhKgR0pV9e8X8u8VqD3v5G7rN0kZ1JmW4xY6tB5sH2cKe'),
('engineer@datatrust.local', 'Vedant Chaudhari',  'engineer', '$2b$12$LJ3m5ZQOHhKgR0pV9e8X8u8VqD3v5G7rN0kZ1JmW4xY6tB5sH2cKe'),
('steward@datatrust.local',  'Aricia Dubey',      'steward',  '$2b$12$LJ3m5ZQOHhKgR0pV9e8X8u8VqD3v5G7rN0kZ1JmW4xY6tB5sH2cKe'),
('analyst@datatrust.local',  'Dhanshri Deshpande','analyst',  '$2b$12$LJ3m5ZQOHhKgR0pV9e8X8u8VqD3v5G7rN0kZ1JmW4xY6tB5sH2cKe'),
('viewer@datatrust.local',   'Test Viewer',       'viewer',   '$2b$12$LJ3m5ZQOHhKgR0pV9e8X8u8VqD3v5G7rN0kZ1JmW4xY6tB5sH2cKe');
