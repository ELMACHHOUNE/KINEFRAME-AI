const dbName = process.env.MONGO_INITDB_DATABASE || "kineframe";
const appUsername = process.env.MONGO_APP_USERNAME || "kineframe";
const appPassword = process.env.MONGO_APP_PASSWORD;

db = db.getSiblingDB(dbName);

if (appPassword) {
  db.createUser({
    user: appUsername,
    pwd: appPassword,
    roles: [{ role: "readWrite", db: dbName }],
  });
}

[
  "users",
  "refresh_tokens",
  "password_reset_tokens",
  "projects",
  "storyboard_pages",
  "assets",
  "panels",
  "analyses",
  "scenes",
  "shots",
  "timelines",
  "timeline_versions",
  "render_jobs",
  "exports",
  "notifications",
  "audit_logs",
  "ai_usage",
].forEach((name) => {
  if (!db.getCollectionNames().includes(name)) db.createCollection(name);
});

