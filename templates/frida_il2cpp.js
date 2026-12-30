'use strict';
/*
 * frida_il2cpp.js — Unity IL2CPP native hook template (arm64, Frida)
 *
 * 1. Dump the game with Il2CppDumper and read dump.cs:
 *      class Player { public float hp; // 0x20 ... void Update(); // RVA: 0x... }
 * 2. Replace every PLACEHOLDER below (RVA / offsets / caps) with values from that dump.
 * 3. Run:  frida -U -f com.target.game -l frida_il2cpp.js --no-pause
 *    or attach: frida -U com.target.game -l frida_il2cpp.js
 *
 * This template hooks an instance method by RVA and edits an instance field through the
 * `this` pointer (arm64: x0). It does NOT use il2cpp exports or frida-il2cpp-bridge, so it
 * keeps working across bridge API changes. If the method is inlined or removed, read/write
 * the field from another hooked method that receives the same Player instance.
 *
 * Only run against your own test build / training mode. Keep the game version pinned to the dump.
 */

const CFG = {
    moduleName: 'libil2cpp.so',
    rva: {
        playerUpdate: 0x1A2B3C,        // PLACEHOLDER: Player$$Update RVA from dump.cs
        // playerTick: 0x0,             // optional second entry point
    },
    offsets: {
        playerHp: 0x20,                // PLACEHOLDER: float hp
        playerMaxHp: 0x24,             // PLACEHOLDER: float maxHp
        playerTeam: 0x28,              // PLACEHOLDER: int team
        playerAlive: 0x2C,             // PLACEHOLDER: bool alive
        arrayLength: 0x18,             // Il2CppArray.max_length (arm64)
        arrayData: 0x20                // Il2CppArray element start (arm64)
    },
    maxHp: 100.0,
    lowHp: 30.0,
    minWriteIntervalMs: 200,           // throttle writes, never write every frame
    maxArrayCount: 512,
    selfTestOnly: false
};

let lib = null;
let base = null;
let writeCount = 0;
let lastWriteMs = 0;
let lastLogMs = 0;
let updateHook = null;

function ms() { return Date.now(); }

/** Read an Il2CppString* as a JS string (x64/arm64 layout). */
function readIl2CppString(strPtr) {
    if (!strPtr || strPtr.isNull()) return '';
    try {
        const len = strPtr.add(0x10).readS32();
        if (len <= 0 || len > 128) return '';
        return strPtr.add(0x14).readUtf16String(len) || '';
    } catch (e) {
        return '';
    }
}

/**
 * Read an Il2CppArray* of object pointers.
 * @param {NativePointer} arrPtr
 * @param {number} maxCount safety cap
 * @returns {NativePointer[]}
 */
function readPtrArray(arrPtr, maxCount) {
    const out = [];
    if (!arrPtr || arrPtr.isNull()) return out;
    try {
        const len = arrPtr.add(CFG.offsets.arrayLength).readS32();
        const n = Math.min(len, maxCount || CFG.maxArrayCount);
        for (let i = 0; i < n; i++) {
            const p = arrPtr.add(CFG.offsets.arrayData + i * 8).readPointer();
            if (!p.isNull()) out.push(p);
        }
    } catch (e) {
        console.error('[!] readPtrArray failed: ' + e);
    }
    return out;
}

/**
 * Example: scan a bounded readable range for a byte pattern (debug only).
 * Keep ranges small; scanning all memory in a live game causes hitches and is easy to detect.
 */
function scanSmallRange(rangeBase, rangeSize, pattern) {
    if (!rangeBase || rangeSize <= 0 || rangeSize > 8 * 1024 * 1024) return [];
    try {
        return Memory.scanSync(rangeBase, rangeSize, pattern);
    } catch (e) {
        console.error('[!] scan failed: ' + e);
        return [];
    }
}

function onPlayerUpdate() {
    return {
        onEnter(args) {
            this.self = args[0]; // arm64: x0 = this
        },
        onLeave() {
            const self = this.self;
            if (!self || self.isNull()) return;
            try {
                const alive = self.add(CFG.offsets.playerAlive).readU8() !== 0;
                const hp = self.add(CFG.offsets.playerHp).readFloat();
                const maxHp = self.add(CFG.offsets.playerMaxHp).readFloat();
                if (!alive || maxHp <= 1 || hp <= 0) return;

                // Example safe write: only top up when low, throttled. Real cheats should use
                // an explicit config/key gate; this template is intentionally conservative.
                if (hp < CFG.lowHp && ms() - lastWriteMs >= CFG.minWriteIntervalMs) {
                    self.add(CFG.offsets.playerHp).writeFloat(Math.min(CFG.maxHp, maxHp));
                    lastWriteMs = ms();
                    writeCount++;
                }

                if (ms() - lastLogMs >= 1000) {
                    lastLogMs = ms();
                    const team = self.add(CFG.offsets.playerTeam).readS32();
                    console.log(`[hp] self=${self} hp=${hp.toFixed(1)}/${maxHp.toFixed(1)} team=${team} writes=${writeCount}`);
                }
            } catch (e) {
                console.error('[!] Player.Update onLeave failed: ' + e);
            }
        }
    };
}

function installHooks() {
    const addr = base.add(CFG.rva.playerUpdate);
    updateHook = Interceptor.attach(addr, onPlayerUpdate());
    console.log(`[+] hooked Player.Update @ ${addr} (module base ${base})`);
    send({ type: 'hooked', address: addr.toString(), base: base.toString() });
}

function main() {
    lib = Process.findModuleByName(CFG.moduleName);
    if (!lib) {
        console.error(`[!] module ${CFG.moduleName} not found. Is the game running and is this the right ABI?`);
        return;
    }
    base = lib.base;
    console.log(`[+] ${CFG.moduleName} base=${base} size=${lib.size}`);

    // Sanity: the configured RVA must be inside the executable module.
    if (CFG.rva.playerUpdate === 0 || CFG.rva.playerUpdate >= lib.size) {
        console.error('[!] CFG.rva.playerUpdate is a placeholder or outside the module; fill it from dump.cs first.');
        return;
    }
    if (CFG.selfTestOnly) {
        console.log('[i] selfTestOnly=true: not installing hooks.');
        return;
    }
    installHooks();
}

setImmediate(() => {
    try {
        main();
    } catch (e) {
        console.error('[!] fatal: ' + e);
    }
});
