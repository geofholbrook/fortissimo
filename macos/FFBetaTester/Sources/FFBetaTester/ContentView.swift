import SwiftUI

struct ContentView: View {
    @EnvironmentObject private var model: AppModel

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("FFBetaTester")
                .font(.largeTitle)
            sourceRow
            librariesRow
            versionRow
            tagList
            serverRow
            Text(model.status)
                .foregroundStyle(.secondary)
                .textSelection(.enabled)
            Spacer()
        }
        .padding(20)
        .disabled(model.busy)
    }

    private var sourceRow: some View {
        VStack(alignment: .leading) {
            Text("Source")
                .font(.headline)
            Text(model.copyPath)
                .textSelection(.enabled)
        }
    }

    private var librariesRow: some View {
        HStack {
            VStack(alignment: .leading) {
                Text("OpenMusic libraries")
                    .font(.headline)
                Text(model.librariesPath)
                    .textSelection(.enabled)
            }
            Spacer()
            Button("Choose…") {
                model.chooseLibraries()
            }
        }
    }

    private var versionRow: some View {
        HStack {
            Text("Installed version")
                .font(.headline)
            Text(model.installedVersion)
            Spacer()
            Button("Refresh Tags") {
                Task { await model.refreshTags() }
            }
            Button(model.actionTitle) {
                model.installOrCheckout()
            }
            .disabled(model.copyPath.isEmpty)
        }
    }

    private var tagList: some View {
        VStack(alignment: .leading) {
            Text("Versions")
                .font(.headline)
            if model.tags.isEmpty {
                Text("No tags available")
                    .foregroundStyle(.secondary)
            } else {
                Table(model.tags, selection: $model.selectedTag) {
                    TableColumn("Version", value: \.name)
                        .width(min: 70, ideal: 80, max: 120)
                    TableColumn("Description", value: \.message)
                }
                .frame(minHeight: 180)
            }
        }
    }

    private var serverRow: some View {
        HStack {
            Circle()
                .fill(model.serverOn ? Color.green : Color.red)
                .frame(width: 12, height: 12)
            Text(model.serverOn ? "Server on" : "Server off")
            Spacer()
            Button(model.serverOn ? "Stop Server" : "Start Server") {
                model.toggleServer()
            }
        }
    }
}
