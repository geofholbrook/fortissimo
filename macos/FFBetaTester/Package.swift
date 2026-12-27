// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "FFBetaTester",
    platforms: [.macOS(.v13)],
    products: [
        .executable(name: "FFBetaTester", targets: ["FFBetaTester"]),
        .library(name: "FFBetaTesterCore", targets: ["FFBetaTesterCore"]),
    ],
    targets: [
        .target(name: "FFBetaTesterCore"),
        .executableTarget(
            name: "FFBetaTester",
            dependencies: ["FFBetaTesterCore"]
        ),
        .executableTarget(
            name: "FFBetaTesterCheck",
            dependencies: ["FFBetaTesterCore"]
        ),
    ]
)
