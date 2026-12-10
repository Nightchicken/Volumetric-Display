const std = @import("std");

pub fn build(b: *std.Build) void {
    const optimize = b.standardOptimizeOption(.{ .preferred_optimize_mode = .ReleaseSmall });

    const fw_target = b.resolveTargetQuery(.{
        .cpu_arch = .thumb,
        .os_tag = .freestanding,
        .abi = .eabihf,
        .cpu_model = .{ .explicit = &std.Target.arm.cpu.cortex_m33 },
    });

    const fw = b.addExecutable(.{
        .name = "volumetric",
        .root_module = b.createModule(.{
            .root_source_file = b.path("src/main.zig"),
            .target = fw_target,
            .optimize = optimize,
            .single_threaded = true,
            .strip = false,
        }),
    });
    fw.entry = .{ .symbol_name = "resetHandler" };
    fw.setLinkerScript(b.path("linker.ld"));
    b.installArtifact(fw);

    const bin = fw.addObjCopy(.{ .format = .bin });

    const host = b.graph.host;
    const uf2_tool = b.addExecutable(.{
        .name = "uf2",
        .root_module = b.createModule(.{
            .root_source_file = b.path("tools/uf2.zig"),
            .target = host,
            .optimize = .ReleaseSafe,
        }),
    });
    const uf2_run = b.addRunArtifact(uf2_tool);
    uf2_run.addFileArg(bin.getOutput());
    const uf2_out = uf2_run.addOutputFileArg("volumetric.uf2");
    const install_uf2 = b.addInstallBinFile(uf2_out, "volumetric.uf2");
    b.getInstallStep().dependOn(&install_uf2.step);

    const test_step = b.step("test", "Run host-side unit tests");
    for ([_][]const u8{ "src/geometry.zig", "src/rotor.zig", "src/color.zig", "tools/uf2.zig" }) |path| {
        const t = b.addTest(.{ .root_module = b.createModule(.{
            .root_source_file = b.path(path),
            .target = host,
            .optimize = .Debug,
        }) });
        test_step.dependOn(&b.addRunArtifact(t).step);
    }
}
