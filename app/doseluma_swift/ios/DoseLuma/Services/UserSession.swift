import Combine
import Foundation

// MARK: - User Role

enum UserRole: String, Codable, CaseIterable {
    case patient   = "patient"
    case caregiver = "caregiver"
    case both      = "both"

    var label: String {
        switch self {
        case .patient:   return "Patient"
        case .caregiver: return "Caregiver"
        case .both:      return "Both"
        }
    }

    var icon: String {
        switch self {
        case .patient:   return "person.fill"
        case .caregiver: return "person.2.fill"
        case .both:      return "person.2.circle.fill"
        }
    }

    var description: String {
        switch self {
        case .patient:   return "I take medications and want to track my adherence"
        case .caregiver: return "I monitor someone else's medication adherence"
        case .both:      return "I take medications and also care for others"
        }
    }

    var showsPatientTabs: Bool { self == .patient || self == .both }
    var showsCaregiverTab: Bool { self == .caregiver || self == .both }
}

// MARK: - User Profile

struct UserProfile: Codable {
    let id: String
    let username: String
    let displayName: String
    let phone: String
    let role: UserRole
}

// MARK: - UserSession
// Manages authentication state, onboarding, and current user identity.

@MainActor
final class UserSession: NSObject, ObservableObject {
    static let shared = UserSession()
    private override init() {
        super.init()

        load()
        // Re-publish ServerConfiguration changes to ensure hasCompletedOnboarding is reactive
        ServerConfiguration.shared.objectWillChange
            .receive(on: RunLoop.main)
            .sink { [weak self] _ in 

                self?.objectWillChange.send() 
            }
            .store(in: &cancellables)
    }

    private var cancellables = Set<AnyCancellable>()

    @Published var currentUser: UserProfile?
    @Published var isLoading = false
    @Published var errorMessage: String?

    var isLoggedIn: Bool { currentUser != nil }
    var hasCompletedOnboarding: Bool { isLoggedIn }

    private let tokenKey       = "doseluma.userToken"
    private let profileKey     = "doseluma.userProfile"

    /// Refresh the backend session via the server's generic refresh endpoint.
    func refreshJWT() async -> Bool {
        guard let token = self.token, !token.isEmpty else {
            return false
        }

        do {
            let resp: AuthRefreshResponse = try await APIClient.shared.post(
                "/api/auth/refresh",
                body: ["token": token]
            )

            guard token == self.token else { return false }
            persist(UserProfile(id: resp.userID, username: currentUser?.username ?? resp.displayName,
                               displayName: resp.displayName, phone: resp.phone ?? "",
                               role: UserRole(rawValue: resp.role) ?? .patient),
                   token: resp.token)
            return true
        } catch {
            if case APIError.httpError(401, _) = error, token == self.token {
                logout()
            }
            return false
        }
    }

    // MARK: Persistence

    private func load() {
        if let data = UserDefaults.standard.data(forKey: profileKey),
           let profile = try? JSONDecoder().decode(UserProfile.self, from: data) {
            currentUser = profile

            // The cached profile can go stale (e.g. a name edited directly in
            // users.json on the backend) since nothing else proactively
            // re-syncs it. Refresh from the server on launch so it self-heals.
            Task { await self.refreshJWT() }
        }
    }

    func persist(_ profile: UserProfile, token: String) {
        UserDefaults.standard.set(token, forKey: tokenKey)
        if currentUser?.id != profile.id {
            SyncService.shared.selectProfile(profile.id)
        }
        currentUser = profile
        if let data = try? JSONEncoder().encode(profile) {
            UserDefaults.standard.set(data, forKey: profileKey)
            UserDefaults.standard.synchronize() // Force immediate save
        }
    }

    /// Update the phone number locally and sync to server.
    func updatePhoneNumber(_ phone: String) {
        guard var profile = currentUser else { return }
        profile = UserProfile(
            id: profile.id,
            username: profile.username,
            displayName: profile.displayName,
            phone: phone,
            role: profile.role
        )
        persist(profile, token: UserDefaults.standard.string(forKey: tokenKey) ?? "")

        // Sync to server asynchronously
        Task {
            do {
                let _: EmptyResponse = try await APIClient.shared.postWithUserToken(
                    "/api/user/profile",
                    body: ["phone": phone] as [String: String],
                    userToken: UserDefaults.standard.string(forKey: tokenKey) ?? ""
                )
            } catch {
                errorMessage = "Could not sync profile changes."
            }
        }
    }

    var token: String? {
        UserDefaults.standard.string(forKey: tokenKey)
    }

    // MARK: Auth

    func register(username: String, displayName: String, phone: String, password: String, role: UserRole) async {
        isLoading = true
        errorMessage = nil
        do {
            let resp: AuthResponse = try await APIClient.shared.post(
                "/api/auth/register",
                body: RegisterRequest(username: username, displayName: displayName,
                                     phone: phone, password: password, role: role.rawValue)
            )

            let profileRole = UserRole(rawValue: resp.role) ?? role
            persist(UserProfile(id: resp.userID, username: username,
                               displayName: resp.displayName, phone: phone, role: profileRole),
                   token: resp.token)
        } catch {
            errorMessage = error.localizedDescription
        }
        isLoading = false
    }

    func setProfilePassword(_ password: String) async throws {
        guard let user = currentUser, let token else { throw APIError.notConfigured }
        let _: AuthResponse = try await APIClient.shared.postWithUserToken(
            "/api/auth/register",
            body: RegisterRequest(username: user.username, displayName: user.displayName,
                                  phone: user.phone, password: password, role: user.role.rawValue),
            userToken: token
        )
    }

    func logout() {
        VoiceSessionModel.shared.stop()
        BackendClient.shared.disconnect()
        currentUser = nil
        SyncService.shared.selectProfile(nil)
        UserDefaults.standard.removeObject(forKey: tokenKey)
        UserDefaults.standard.removeObject(forKey: profileKey)
    }

    func registerPushToken(_ deviceToken: String) {
        guard let user = currentUser, let token = self.token else { return }
        let deviceID = UserDefaults.standard.string(forKey: "doseluma.device_id") ?? ""
        let payload = PushTokenRequest(userID: user.id, deviceToken: deviceToken, deviceID: deviceID)
        Task {
            do {
                let _: EmptyResponse = try await APIClient.shared.postWithUserToken(
                    "/api/users/push-token", body: payload, userToken: token
                )
            } catch {
                errorMessage = "Could not register notifications."
            }
        }
    }
}

// MARK: - API Request/Response types
// Note: Authentication models (RegisterRequest, AuthResponse, EmptyResponse) 
// are now defined in AuthenticationModels.swift

struct PushTokenRequest: Encodable {
    let userID: String
    let deviceToken: String
    let deviceID: String
    enum CodingKeys: String, CodingKey {
        case userID      = "user_id"
        case deviceToken = "device_token"
        case deviceID    = "device_id"
    }
}

