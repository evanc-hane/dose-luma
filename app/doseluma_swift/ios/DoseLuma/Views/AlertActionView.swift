import SwiftUI

struct AlertActionView: View {
    let alert: MissedAlert
    var phone: String? = nil
    let onAction: (String) -> Void
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            List {
                Section {
                    Label(alert.title, systemImage: "exclamationmark.triangle.fill")
                        .font(.headline)
                        .foregroundStyle(alert.priority == "critical" ? Color.red : Color.orange)
                    Text(alert.patientName)
                    Text(alert.medicationName)
                    Text(alert.scheduledDate).foregroundStyle(.secondary)
                }
                #if os(iOS)
                if let phone {
                    let digits = phone.filter { $0.isNumber || $0 == "+" }
                    if !digits.isEmpty, let call = URL(string: "tel:" + digits),
                       let message = URL(string: "sms:" + digits) {
                        Section("Contact") {
                            Link("Call patient", destination: call)
                            Link("Open Messages", destination: message)
                        }
                    }
                }
                #endif
                Section {
                    Button("Acknowledge alert") {
                        onAction("acknowledged")
                        dismiss()
                    }
                } footer: {
                    Text("Acknowledging stops further escalation for this alert. Opening a call or message does not acknowledge it.")
                }
            }
            .navigationTitle("Check-in alert")
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Close") { dismiss() }
                }
            }
        }
    }
}
