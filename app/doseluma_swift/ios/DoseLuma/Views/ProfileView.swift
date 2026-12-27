import SwiftUI

// MARK: - Profile View
//
// Shows the logged-in user's profile info, role, linked people, and logout.

struct ProfileView: View {
    @EnvironmentObject private var session: UserSession
    @State private var showLogoutConfirm = false
    @State private var phoneInput = ""
    @State private var caregiverID = ""
    @State private var password = ""
    @State private var feedback = ""
    @State private var showRestore = false
    @State private var confirmSharing = false
    @ObservedObject private var sync = SyncService.shared

    var body: some View {
        NavigationStack {
            List {
                // Profile header
                Section {
                    if let user = session.currentUser {
                        HStack(spacing: 16) {
                            Circle()
                                .fill(Color.blue.opacity(0.15))
                                .frame(width: 60, height: 60)
                                .overlay(
                                    Text(String(user.displayName.prefix(1)).uppercased())
                                        .font(.title.bold())
                                        .foregroundStyle(.blue)
                                )
                            VStack(alignment: .leading, spacing: 4) {
                                Text(user.displayName)
                                    .font(.title3.bold())
                                Text("@\(user.username)")
                                    .font(.subheadline)
                                    .foregroundStyle(.secondary)
                                Label(user.role.label, systemImage: user.role.icon)
                                    .font(.caption)
                                    .foregroundStyle(.blue)
                            }
                        }
                        .padding(.vertical, 4)
                    }
                }

                // Contact info — editable
                if let user = session.currentUser {
                    Section {
                        TextField("Phone number", text: $phoneInput)
                            #if os(iOS)
                            .keyboardType(.phonePad)
                            #endif
                            .onAppear { phoneInput = user.phone }
                            .onSubmit {
                                session.updatePhoneNumber(phoneInput.trimmingCharacters(in: .whitespacesAndNewlines))
                            }
                    } header: {
                        Text("Contact")
                    } footer: {
                        Text("Tap Return to save your phone number")
                    }
                }

                // Role info
                if let user = session.currentUser {
                    Section {
                        HStack {
                            Image(systemName: user.role.icon)
                                .foregroundStyle(.blue)
                                .frame(width: 28)
                            VStack(alignment: .leading, spacing: 2) {
                                Text(user.role.label)
                                    .font(.body)
                                Text(user.role.description)
                                    .font(.caption)
                                    .foregroundStyle(.secondary)
                            }
                        }
                    } header: {
                        Text("Role")
                    }
                }

                if let user = session.currentUser {
                    if let issue = sync.issue {
                        Section("Device sync") {
                            Label(issue, systemImage: "icloud.slash")
                            if sync.hasConflict {
                                Button("Review restore options") { showRestore = true }
                            }
                        }
                    }
                    Section("Profile password") {
                        SecureField("At least 10 characters", text: $password)
                        Button("Set password") {
                            Task {
                                do {
                                    try await session.setProfilePassword(password)
                                    password = ""
                                    feedback = "Profile password saved."
                                } catch { feedback = error.localizedDescription }
                            }
                        }
                        .disabled(password.count < 10)
                        Text("If you used a name-only profile, set a password before signing out.")
                            .font(.footnote)
                    }
                    Section("Caregiver access") {
                        if user.role.showsCaregiverTab {
                            Text("Share your ID with the person you care for.")
                            Text(user.id).textSelection(.enabled)
                        }
                        if user.role.showsPatientTabs {
                            TextField("Caregiver ID", text: $caregiverID)
                            Button("Allow access") { confirmSharing = true }
                                .disabled(!validID)
                            Button("Revoke access", role: .destructive) { share(false) }
                                .disabled(!validID)
                        }
                    }
                    if !feedback.isEmpty { Text(feedback).accessibilityLabel(feedback) }
                }

                // Account actions
                Section {
                    Button("Log Out", role: .destructive) {
                        showLogoutConfirm = true
                    }
                }
            }
            #if os(iOS)
            .navigationTitle("Profile")
            #endif
            .confirmationDialog("Replace local medications and history with the server copy?",
                                isPresented: $showRestore, titleVisibility: .visible) {
                Button("Replace local data", role: .destructive) {
                    Task { await sync.restoreAfterConfirmation() }
                }
                Button("Keep local changes", role: .cancel) {}
            }
            .alert("Share your care information?", isPresented: $confirmSharing) {
                Button("Allow access") { share(true) }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("This caregiver can see your phone, medications and history. For the scheduled profile, this includes alerts and acknowledgement access.")
            }
            .confirmationDialog("Log Out?", isPresented: $showLogoutConfirm) {
                Button("Log Out", role: .destructive) {
                    session.logout()
                }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("You will need to log in again to use DoseLuma.")
            }
        }
    }

    private var validID: Bool {
        caregiverID.count == 32 && caregiverID.allSatisfy { $0.isHexDigit }
    }

    private func share(_ allowed: Bool) {
        Task {
            do {
                try await APIClient.shared.setSharing(with: caregiverID.lowercased(), allowed: allowed)
                feedback = allowed ? "Access granted." : "Access revoked."
            } catch { feedback = error.localizedDescription }
        }
    }
}
