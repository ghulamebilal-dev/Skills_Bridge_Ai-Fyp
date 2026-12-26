export default function PrivacyPage() {
  return (
    <div className="mx-auto max-w-3xl px-4 py-14 sm:px-6">
      <h1 className="text-3xl font-extrabold text-[#0A2540]">Privacy Policy</h1>
      <div className="mt-6 space-y-4 text-[#0F2A44]">
        <p>SkillBridge AI collects the account, profile, booking and communication data needed to
          operate the marketplace. Passwords are stored only as Argon2 hashes; refresh and
          action tokens are stored hashed.</p>
        <p>Teacher credential documents are private: they are never publicly accessible and can be
          opened only by the uploading teacher and platform administrators for verification.</p>
        <p>Public teacher profiles show the information teachers choose to publish (name, headline,
          biography, subjects, levels, ratings and approved listings). Student booking details are
          visible only to the student, the relevant teacher and administrators.</p>
        <p>Administrative actions are recorded in an audit log for accountability. We do not sell
          personal data. For data requests, contact us through the Contact page.</p>
        <p className="text-sm text-[#5B7290]">This policy describes the Phase 1 Final Year Project
          implementation and should be reviewed by qualified counsel before commercial launch.</p>
      </div>
    </div>
  );
}
