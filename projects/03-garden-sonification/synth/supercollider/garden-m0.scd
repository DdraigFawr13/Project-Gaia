// Garden Voice, M0 patch (D-03 code-based synthesis: SuperCollider).
//
// Run: open this file in the SuperCollider IDE, put the cursor anywhere inside
// the outer parentheses and press Ctrl+Enter (Cmd+Enter on a Mac). Then start
//   python bridge.py --synthetic --speed 60 --preset ../presets/m0-bench.toml
// from host/, or the live bridge once the node is plugged in.
//
// Listens on the language port (57120 by default) for the addresses the
// bridge sends: /garden/<voice>/<target> <value>. Voice names match
// presets/m0-bench.toml.
//
// Not run yet: SuperCollider could not be installed in the session that wrote
// this. First job: run it and fix anything the post window reports.
(
s.waitForBoot {
    SynthDef(\gardenDrone, { |freq = 146.8, cutoff = 1200, amp = 0.15, gate = 1|
        var env = EnvGen.kr(Env.asr(3, 1, 3), gate, doneAction: 2);
        var sig = Saw.ar(freq.lag(1.5) * [1, 1.004, 0.5], [1, 1, 0.5]).sum;
        sig = RLPF.ar(sig, cutoff.lag(1), 0.35);
        Out.ar(0, Pan2.ar(sig * amp * env, 0));
    }).add;

    SynthDef(\gardenBell, { |freq = 587.3, amp = 0.2|
        var env = EnvGen.kr(Env.perc(0.005, 4), doneAction: 2);
        var sig = SinOsc.ar(freq * [1, 2.01, 3.03], 0, [1, 0.4, 0.2]).sum;
        Out.ar(0, Pan2.ar(sig * amp * env, 0));
    }).add;

    s.sync;
    ~drone.free;
    ~drone = Synth(\gardenDrone);

    OSCdef(\gardenLightPitch, { |msg|
        ~drone.set(\freq, msg[1].midicps);
    }, '/garden/light_pitch/pitch');

    OSCdef(\gardenHumidity, { |msg|
        ~drone.set(\cutoff, msg[1]);
    }, '/garden/humidity_brightness/filter_cutoff');

    OSCdef(\gardenBreath, { |msg|
        Synth(\gardenBell, [\freq, [74, 76, 81].choose.midicps]);
    }, '/garden/breath_bell/trigger');

    "Garden M0 patch ready on port %".format(NetAddr.langPort).postln;
};
)

// Stop: Ctrl+. (Cmd+. on a Mac), or run:
// ~drone.release(3); OSCdef(\gardenLightPitch).free; OSCdef(\gardenHumidity).free; OSCdef(\gardenBreath).free;
