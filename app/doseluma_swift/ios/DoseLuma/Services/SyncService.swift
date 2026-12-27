import Foundation
import Combine

@MainActor
final class SyncService: ObservableObject {
    static let shared = SyncService()
    @Published private(set) var issue: String?
    @Published private(set) var hasConflict = false
    private var nextSync = Date.distantPast
    private var delay: TimeInterval = 2
    private var pendingKey: String { "doseluma.\(medicationStore?.profileID ?? "").pendingConfirmations" }
    private var pendingIDs: [String] {
        get { UserDefaults.standard.stringArray(forKey: pendingKey) ?? [] }
        set { UserDefaults.standard.set(newValue, forKey: pendingKey) }
    }
    private var revisionKey: String { "doseluma.\(medicationStore?.profileID ?? "").revision" }

    private weak var medicationStore: MedicationStore?
    private var heartbeatTask: Task<Void, Never>?
    private var isSyncInFlight = false
    private var shouldSyncImmediately = true
    private var currentScreen = "Schedule"
    private var latestVitals: [LiveVitalReading] = []
    
    // Track recent local changes to prevent server from overwriting them
    private var recentlyDeletedMedicationIDs: Set<UUID> = []

    
    private var deletedMedsKey: String { "doseluma.\(medicationStore?.profileID ?? "").deleted_medication_ids" }

    private var deviceID: String {
        if let id = UserDefaults.standard.string(forKey: "doseluma.device_id"), !id.isEmpty {
            return id
        }
        let id = UUID().uuidString
        UserDefaults.standard.set(id, forKey: "doseluma.device_id")
        return id
    }

    func register(store: MedicationStore) {
        medicationStore = store
        selectProfile(UserSession.shared.currentUser?.id)
        ensureHeartbeatLoop()
    }

    func selectProfile(_ id: String?) {
        medicationStore?.selectProfile(id)
        recentlyDeletedMedicationIDs = []
        latestVitals = []
        if id != nil { loadDeletedMedicationIDs() }
        issue = nil
        hasConflict = false
        shouldSyncImmediately = true
        nextSync = .distantPast
        WatchSessionManager.shared.pushSchedule()
    }
    
    // MARK: - Persistence of Deleted IDs
    
    private func loadDeletedMedicationIDs() {
        guard let data = UserDefaults.standard.data(forKey: deletedMedsKey),
              let uuidStrings = try? JSONDecoder().decode([String].self, from: data) else {
            return
        }
        recentlyDeletedMedicationIDs = Set(uuidStrings.compactMap { UUID(uuidString: $0) })

        // DON'T auto-clear on startup anymore - let them accumulate
        // User can manually clear if needed, or they'll clear after successful sync confirmations
    }
    
    private func saveDeletedMedicationIDs() {
        let uuidStrings = recentlyDeletedMedicationIDs.map { $0.uuidString }
        if let data = try? JSONEncoder().encode(uuidStrings) {
            UserDefaults.standard.set(data, forKey: deletedMedsKey)
        }
    }
    
    /// Clear a specific medication from the deleted list (call this if server confirms deletion)
    func clearDeletedMedication(_ medicationID: UUID) {
        recentlyDeletedMedicationIDs.remove(medicationID)
        saveDeletedMedicationIDs()
    }
    
    /// Clear all deleted medication tracking (for testing/debugging)
    func clearAllDeletedMedications() {
        recentlyDeletedMedicationIDs.removeAll()
        saveDeletedMedicationIDs()
    }

    func updateVisibleScreen(_ screen: String) {
        currentScreen = screen
        requestImmediateSync()
    }

    func syncMedications(_ medications: [Medication]) {
        requestImmediateSync()
    }
    
    func markMedicationDeleted(_ medicationID: UUID) {
        recentlyDeletedMedicationIDs.insert(medicationID)
        saveDeletedMedicationIDs()
        
        // Don't auto-clear anymore - the deletion is permanent until the server properly handles it
        // or until user manually clears the deleted list
    }

    func pushAdherence(_ record: AdherenceRecord, source: AdherenceSource = .phone) {
        if record.status == .taken, medicationStore?.profileID != nil {
            pendingIDs.append(record.id.uuidString)
        }
        requestImmediateSync()
    }

    func uploadVitals(heartRate: Double?, spo2Percent: Double?, hrvMS: Double?, recordedAt: Date = Date()) {
        var readings: [LiveVitalReading] = []
        if let heartRate {
            readings.append(LiveVitalReading(type: "heart_rate", value: heartRate, unit: "bpm",
                                             recordedAt: recordedAt, source: "apple_watch"))
        }
        if let spo2Percent {
            readings.append(LiveVitalReading(type: "spo2", value: spo2Percent, unit: "percent",
                                             recordedAt: recordedAt, source: "apple_watch"))
        }
        if let hrvMS {
            readings.append(LiveVitalReading(type: "hrv_sdnn", value: hrvMS, unit: "ms",
                                             recordedAt: recordedAt, source: "apple_watch"))
        }
        latestVitals = readings
        requestImmediateSync()
    }

    func logPillScan(analysis: PillAnalysis, matches: [MedicationMatch], linkedMedicationID: UUID? = nil) {
        // Only transmit an event count. Images, OCR text and matches stay local.
        guard let token = UserSession.shared.token else { return }
        let event = ["device_id": deviceID, "scan_type": "pill_image",
                     "scanned_at": ISO8601DateFormatter().string(from: Date())]
        Task {
            let _: EmptyResponse? = try? await APIClient.shared.postWithUserToken(
                "/api/scans", body: event, userToken: token)
        }
    }

    private func ensureHeartbeatLoop() {
        guard heartbeatTask == nil else { return }
        heartbeatTask = Task { [weak self] in
            while !Task.isCancelled {
                guard let self else { return }
                await self.syncHeartbeatIfNeeded()
                try? await Task.sleep(nanoseconds: 1_000_000_000)
            }
        }
    }

    private func requestImmediateSync() {
        shouldSyncImmediately = true
        ensureHeartbeatLoop()
    }

    private func syncHeartbeatIfNeeded() async {
        guard !hasConflict, shouldSyncImmediately || Date() >= nextSync else { return }
        guard let medicationStore,
              ServerConfiguration.shared.isConfigured,
              let currentUser = UserSession.shared.currentUser,
              medicationStore.profileID == currentUser.id, currentUser.role.showsPatientTabs,
              let token = UserSession.shared.token,
              !token.isEmpty else {
            return
        }
        guard !isSyncInFlight else { return }

        let generation = medicationStore.editGeneration
        shouldSyncImmediately = false
        isSyncInFlight = true
        defer { isSyncInFlight = false }

        let snapshot = MobileSnapshotPayload(
            timeWindows: medicationStore.sortedTimeWindows.map(SyncTimeWindow.init),
            medications: medicationStore.medications.map(SyncMedication.init),
            adherenceRecords: medicationStore.adherenceRecords.map(SyncAdherenceRecord.init),
            vitals: latestVitals,
            ui: SyncUIState(
                currentScreen: currentScreen,
                activeMedicationCount: medicationStore.medications.filter(\.isActive).count,
                adherenceRecordCount: medicationStore.adherenceRecords.count,
                timeWindowCount: medicationStore.timeWindows.count
            )
        )

        let request = MobileSyncRequest(
            deviceID: deviceID,
            currentScreen: currentScreen,
            revision: UserDefaults.standard.integer(forKey: revisionKey),
            snapshot: snapshot
        )

        do {
            let response: MobileSyncResponse = try await APIClient.shared.postWithUserToken(
                "/api/mobile/sync",
                body: request,
                userToken: token
            )
            guard currentUser.id == medicationStore.profileID, token == UserSession.shared.token else { return }
            if let revision = response.revision {
                UserDefaults.standard.set(revision, forKey: revisionKey)
            }
            guard generation == medicationStore.editGeneration else {
                requestImmediateSync()
                return
            }
            try apply(response, to: medicationStore)
            // Only explicit phone/watch actions enter this queue. Never infer a
            // dose from an uploaded snapshot, a transcript or an OCR match.
            for id in pendingIDs {
                guard token == UserSession.shared.token else { return }
                if let record = medicationStore.adherenceRecords.first(where: { $0.id.uuidString == id }),
                   Calendar.current.isDateInToday(record.scheduledDate) {
                    do { try await APIClient.shared.confirmDose(record, token: token) }
                    catch APIError.httpError(let code, _) where [403, 404, 409].contains(code) {
                        // Local-only window, no voice schedule, or already locked.
                    }
                }
                guard token == UserSession.shared.token else { return }
                pendingIDs.removeAll { $0 == id }
            }
            delay = 2
            issue = nil
            nextSync = Date().addingTimeInterval(30)
        } catch {
            guard token == UserSession.shared.token else { return }
            if case APIError.httpError(409, _) = error { hasConflict = true }
            issue = hasConflict ? "Another device has a newer snapshot. Local changes are paused."
                                : "Sync delayed. Your changes are saved on this device."
            nextSync = Date().addingTimeInterval(delay)
            delay = min(60, delay * 2)
        }
    }

    func restoreAfterConfirmation() async {
        guard hasConflict, !isSyncInFlight, let store = medicationStore else { return }
        let before = store.editGeneration
        isSyncInFlight = true
        defer { isSyncInFlight = false }
        do {
            let response: MobileSyncResponse = try await APIClient.shared.getWithUserToken("/api/mobile/sync")
            guard before == store.editGeneration, store.profileID == UserSession.shared.currentUser?.id,
                  let revision = response.revision else { return }
            try apply(response, to: store, replacing: true)
            UserDefaults.standard.set(revision, forKey: revisionKey)
            pendingIDs = []
            clearAllDeletedMedications()
            issue = nil
            hasConflict = false
            requestImmediateSync()
        } catch {
            issue = "Could not load the server copy. Local data is unchanged."
        }
    }

    private func apply(_ response: MobileSyncResponse, to store: MedicationStore, replacing: Bool = false) throws {
        let meds = response.medications.compactMap(\.asMedication)
        let records = response.adherenceRecords.compactMap(\.asAdherenceRecord)
        let windows = response.timeWindows.compactMap(\.asTimeWindow)
        guard meds.count == response.medications.count, records.count == response.adherenceRecords.count,
              windows.count == response.timeWindows.count else { throw URLError(.cannotParseResponse) }
        let visible = meds.filter { replacing || !recentlyDeletedMedicationIDs.contains($0.id) }
        if !replacing, visible == store.medications, windows == store.sortedTimeWindows,
           records.map(\.id) == store.adherenceRecords.map(\.id) { return }
        store.applyAuthoritativeSnapshot(medications: visible, adherenceRecords: records, timeWindows: windows)
    }
}

enum AdherenceSource: String, Encodable {
    case phone = "phone"
    case watch = "watch"
}

private struct MobileSyncRequest: Encodable {
    let deviceID: String
    let currentScreen: String
    let revision: Int
    let snapshot: MobileSnapshotPayload

    enum CodingKeys: String, CodingKey {
        case deviceID = "device_id"
        case currentScreen = "current_screen"
        case snapshot, revision
    }
}

private struct MobileSnapshotPayload: Encodable {
    let timeWindows: [SyncTimeWindow]
    let medications: [SyncMedication]
    let adherenceRecords: [SyncAdherenceRecord]
    let vitals: [LiveVitalReading]
    let ui: SyncUIState

    enum CodingKeys: String, CodingKey {
        case medications, vitals, ui
        case timeWindows = "time_windows"
        case adherenceRecords = "adherence_records"
    }
}

private struct SyncUIState: Encodable {
    let currentScreen: String
    let activeMedicationCount: Int
    let adherenceRecordCount: Int
    let timeWindowCount: Int

    enum CodingKeys: String, CodingKey {
        case currentScreen = "current_screen"
        case activeMedicationCount = "active_medication_count"
        case adherenceRecordCount = "adherence_record_count"
        case timeWindowCount = "time_window_count"
    }
}

private struct SyncTimeWindow: Encodable {
    let id: String
    let name: String
    let icon: String
    let colorHex: String
    let openHour: Int
    let openMinute: Int
    let closeHour: Int
    let closeMinute: Int
    let sortOrder: Int

    init(_ window: TimeWindow) {
        id = window.id
        name = window.name
        icon = window.icon
        colorHex = window.colorHex
        openHour = window.openHour
        openMinute = window.openMinute
        closeHour = window.closeHour
        closeMinute = window.closeMinute
        sortOrder = window.sortOrder
    }
}

private struct SyncMedication: Encodable {
    let id: String
    let name: String
    let dosage: String
    let instructions: String
    let timeWindows: [String]
    let din: String?
    let ndc: String?
    let notes: String?
    let isActive: Bool

    init(_ medication: Medication) {
        id = medication.id.uuidString
        name = medication.name
        dosage = medication.dosage
        instructions = medication.instructions
        timeWindows = medication.timeWindowIDs
        din = medication.din
        ndc = medication.ndc
        notes = medication.notes
        isActive = medication.isActive
    }
}

private struct SyncAdherenceRecord: Encodable {
    let id: String
    let medicationId: String
    let medicationName: String
    let dosage: String
    let window: String
    let scheduledDate: String
    let takenAt: String?
    let status: String
    let source: String

    init(_ record: AdherenceRecord) {
        id = record.id.uuidString
        medicationId = record.medicationId.uuidString
        medicationName = record.medicationName
        dosage = record.dosage
        window = record.windowID
        scheduledDate = ISO8601DateFormatter().string(from: record.scheduledDate)
        takenAt = record.takenAt.map { ISO8601DateFormatter().string(from: $0) }
        status = record.status.rawValue
        source = AdherenceSource.phone.rawValue
    }
}

private struct LiveVitalReading: Encodable {
    let type: String
    let value: Double
    let unit: String
    let recordedAt: String
    let source: String

    enum CodingKeys: String, CodingKey {
        case type, value, unit, source
        case recordedAt = "recorded_at"
    }

    init(type: String, value: Double, unit: String, recordedAt: Date, source: String) {
        self.type = type
        self.value = value
        self.unit = unit
        self.recordedAt = ISO8601DateFormatter().string(from: recordedAt)
        self.source = source
    }
}

private struct MobileSyncResponse: Decodable {
    let revision: Int?
    let serverTime: String?
    let patient: SyncPatientResponse?
    let timeWindows: [SyncTimeWindowResponse]
    let medications: [SyncMedicationResponse]
    let adherenceRecords: [SyncAdherenceRecordResponse]
    let vitals: [SyncVitalResponse]

    enum CodingKeys: String, CodingKey {
        case patient, medications, vitals, revision
        case serverTime = "server_time"
        case timeWindows = "time_windows"
        case adherenceRecords = "adherence_records"
    }
}

private struct SyncPatientResponse: Decodable {
    let id: String
    let displayName: String
    let phone: String
    let role: String

    enum CodingKeys: String, CodingKey {
        case id, phone, role
        case displayName = "display_name"
    }
}

private struct SyncTimeWindowResponse: Decodable {
    let id: String
    let name: String
    let icon: String
    let colorHex: String
    let openHour: Int
    let openMinute: Int
    let closeHour: Int
    let closeMinute: Int
    let sortOrder: Int

    enum CodingKeys: String, CodingKey {
        case id, name, icon
        case colorHex
        case openHour
        case openMinute
        case closeHour
        case closeMinute
        case sortOrder
    }

    var asTimeWindow: TimeWindow? {
        TimeWindow(
            id: id,
            name: name,
            icon: icon,
            colorHex: colorHex,
            openHour: openHour,
            openMinute: openMinute,
            closeHour: closeHour,
            closeMinute: closeMinute,
            sortOrder: sortOrder
        )
    }
}

private struct SyncMedicationResponse: Decodable {
    let id: String
    let name: String
    let dosage: String
    let instructions: String
    let timeWindows: [String]
    let din: String
    let ndc: String
    let notes: String
    let isActive: Bool

    enum CodingKeys: String, CodingKey {
        case id, name, dosage, instructions, din, ndc, notes
        case timeWindows
        case isActive
    }

    var asMedication: Medication? {
        guard let uuid = UUID(uuidString: id) else { return nil }
        return Medication(
            id: uuid,
            name: name,
            dosage: dosage,
            instructions: instructions,
            timeWindowIDs: timeWindows,
            din: din.isEmpty ? nil : din,
            ndc: ndc.isEmpty ? nil : ndc,
            notes: notes.isEmpty ? nil : notes,
            isActive: isActive
        )
    }
}

private struct SyncAdherenceRecordResponse: Decodable {
    let id: String
    let medicationId: String
    let medicationName: String
    let dosage: String
    let window: String
    let scheduledDate: String
    let takenAt: String
    let status: String

    enum CodingKeys: String, CodingKey {
        case id, dosage, window, status
        case medicationId
        case medicationName
        case scheduledDate
        case takenAt
    }

    var asAdherenceRecord: AdherenceRecord? {
        guard let id = UUID(uuidString: id),
              let medicationId = UUID(uuidString: medicationId),
              let status = AdherenceStatus(rawValue: status) else {
            return nil
        }

        guard let scheduled = Self.isoFormatter.date(from: scheduledDate)
            ?? Self.dayFormatter.date(from: scheduledDate) else { return nil }
        let taken = takenAt.isEmpty ? nil : Self.isoFormatter.date(from: takenAt)

        return AdherenceRecord(
            id: id,
            medicationId: medicationId,
            medicationName: medicationName,
            dosage: dosage,
            windowID: window,
            scheduledDate: scheduled,
            takenAt: taken,
            status: status
        )
    }

    private static let isoFormatter = ISO8601DateFormatter()
    private static let dayFormatter: DateFormatter = {
        let formatter = DateFormatter()
        formatter.dateFormat = "yyyy-MM-dd"
        formatter.timeZone = .current
        return formatter
    }()
}

private struct SyncVitalResponse: Decodable {
    let type: String
    let value: Double
    let unit: String
    let recordedAt: String
    let source: String

    enum CodingKeys: String, CodingKey {
        case type, value, unit, source
        case recordedAt = "recorded_at"
    }
}
