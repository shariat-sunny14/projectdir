/* =====================================================================
   TBOX login: weather scenes
   - Snowfall: flakes pile up on the ground, on the lamp shade and on the
     cards; the piles slide off the edges now and then.
   - Rain storm: rain, splashes, lightning; a rabbit walks in and stands
     under the lamp shade.
   Only one scene runs at a time. They swap every 2 minutes by the clock.
   ===================================================================== */
(function () {
    'use strict';

    var SCENE_MS = 2 * 60 * 1000;          // 2 minutes per scene
    var SCENES = ['snow', 'rain'];

    var stage = document.getElementById('stage');
    var canvas = document.getElementById('weatherCanvas');
    if (!stage || !canvas || !canvas.getContext) { return; }
    var ctx = canvas.getContext('2d');
    var flashEl = document.getElementById('weatherFlash');
    var chip = document.getElementById('weatherChip');
    var chipIcon = chip ? chip.querySelector('i') : null;
    var chipName = document.getElementById('weatherName');
    var chipTime = document.getElementById('weatherTime');
    var rabbit = document.getElementById('rabbit');
    var shade = document.querySelector('.shade');
    var panel = document.querySelector('.panel');

    var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var W = 0, H = 0, DPR = 1;

    function resize() {
        DPR = Math.min(window.devicePixelRatio || 1, 2);
        W = window.innerWidth;
        H = window.innerHeight;
        canvas.width = Math.round(W * DPR);
        canvas.height = Math.round(H * DPR);
        canvas.style.width = W + 'px';
        canvas.style.height = H + 'px';
        ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
        MAX_FLAKES = reduced ? 60 : (W > 900 ? 240 : 130);
        MAX_DROPS = reduced ? 80 : (W > 900 ? 380 : 200);
        initGround();
        obstacles.forEach(function (o) { o.cols = null; });
    }

    function rand(a, b) { return a + Math.random() * (b - a); }
    function isLit() { return stage.classList.contains('lit'); }

    /* ---------------- ground snow pile ---------------- */
    var GCOL = 4;                 // px per ground column
    var ground = [];              // fresh snow height per column (from the snowfall)
    var GROUND_MAX = 70;
    var base = [], back = [];     // snow hills that are already there (front + distant)
    var baseLevel = 0;            // 0 = melted away, 1 = full hills
    var sparkles = [];

    // shape of the hills: [x as part of the width, height as part of the screen height]
    var PROFILE = [[0, 0], [0.05, 0.08], [0.15, 0.075], [0.17, 0.11], [0.23, 0.085], [0.27, 0.11], [0.30, 0.08],
        [0.36, 0.13], [0.43, 0.17], [0.50, 0.14], [0.56, 0.10], [0.60, 0.145], [0.65, 0.11], [0.71, 0.21],
        [0.76, 0.165], [0.80, 0.225], [0.835, 0.195], [0.875, 0.23], [0.895, 0.205], [0.94, 0.245], [0.965, 0.235], [1, 0.30]];

    function profileAt(t) {
        if (t <= 0) { return PROFILE[0][1]; }
        for (var k = 1; k < PROFILE.length; k++) {
            if (t <= PROFILE[k][0]) {
                var a = PROFILE[k - 1], b = PROFILE[k], u = (t - a[0]) / (b[0] - a[0]);
                u = (1 - Math.cos(u * Math.PI)) / 2;           // smooth curve between points
                return a[1] + (b[1] - a[1]) * u;
            }
        }
        return PROFILE[PROFILE.length - 1][1];
    }

    function initGround() {
        var n = Math.ceil(W / GCOL) + 2, old = ground;
        ground = new Array(n); base = new Array(n); back = new Array(n);
        var hScale = Math.min(H, 1100);
        for (var i = 0; i < n; i++) {
            var t = (i * GCOL) / W;
            ground[i] = old[i] || 0;
            base[i] = profileAt(t) * hScale + Math.sin(i * 0.53 + 1.3) * 0.8 + Math.sin(i * 0.19) * 2.2 + Math.sin(i * 0.047 + 0.6) * 5;
            var ridge = Math.abs(Math.sin(t * 9.5 + 0.8)) * 0.6 + Math.abs(Math.sin(t * 23 + 2.1)) * 0.25 + Math.sin(t * 61) * 0.04;
            back[i] = (0.12 + ridge * 0.16 + profileAt(t) * 0.55) * hScale;
        }
        sparkles = [];
        for (var s2 = 0; s2 < 140; s2++) { sparkles.push({ i: Math.floor(Math.random() * n), ox: rand(0, GCOL), d: rand(2, 30), ph: rand(0, 6.28), sp: rand(0.01, 0.05) }); }
        snowDirty = true;
    }

    function totalAt(i) { return base[i] * baseLevel + ground[i]; }

    function groundAt(x) {
        var i = Math.max(0, Math.min(ground.length - 1, Math.floor(x / GCOL)));
        return totalAt(i);
    }

    var SPREAD = [0.06, 0.12, 0.18, 0.28, 0.18, 0.12, 0.06];
    function addGround(x, amt) {
        var c = Math.floor(x / GCOL);
        for (var k = 0; k < SPREAD.length; k++) {
            var i = c + k - 3;
            if (i >= 0 && i < ground.length) { ground[i] = Math.min(GROUND_MAX, ground[i] + amt * SPREAD[k]); }
        }
    }

    // snow slides down when one column is much higher than the next (angle of repose)
    function slumpGround() {
        for (var pass = 0; pass < 2; pass++) {
            for (var i = 0; i < ground.length - 1; i++) {
                var d = ground[i] - ground[i + 1];
                if (d > 0.7) { var m = (d - 0.7) * 0.45; ground[i] -= m; ground[i + 1] += m; }
                else if (d < -0.7) { var m2 = (-d - 0.7) * 0.45; ground[i] += m2; ground[i + 1] -= m2; }
            }
        }
    }

    function hillPath(c, hAt, yOff) {
        yOff = yOff || 0;
        c.beginPath();
        c.moveTo(0, H);
        c.lineTo(0, H - hAt(0) + yOff);
        for (var i = 1; i < ground.length; i++) {
            var x = i * GCOL, px = (i - 1) * GCOL;
            c.quadraticCurveTo(px, H - hAt(i - 1) + yOff, (px + x) / 2, H - (hAt(i - 1) + hAt(i)) / 2 + yOff);
        }
        c.lineTo(W, H);
        c.closePath();
    }

    /* The hills are painted on their own canvas a few times a second (not every frame):
       night light from the upper left, slope shading, deeper blue in the hollows,
       a fine powder grain and the warm pool of the lamp. */
    var snowCv = document.createElement('canvas'), sctx = snowCv.getContext('2d');
    var grain = null, snowDirty = true, lastLit = null, renderTick = 0;

    function makeGrain() {
        var g = document.createElement('canvas'); g.width = g.height = 160;
        var gc = g.getContext('2d'), img = gc.createImageData(160, 160);
        for (var p = 0; p < img.data.length; p += 4) {
            var v = Math.random();
            var c = v > 0.5 ? 255 : 0;
            img.data[p] = img.data[p + 1] = img.data[p + 2] = c;
            img.data[p + 3] = Math.random() * 38;
        }
        gc.putImageData(img, 0, 0);
        return g;
    }

    function renderHills() {
        if (snowCv.width !== canvas.width || snowCv.height !== canvas.height) {
            snowCv.width = canvas.width; snowCv.height = canvas.height;
        }
        var c = sctx;
        c.setTransform(DPR, 0, 0, DPR, 0, 0);
        c.clearRect(0, 0, W, H);
        var top = 0, n = ground.length;
        for (var t = 0; t < n; t++) { top = Math.max(top, totalAt(t)); }
        if (top < 0.5) { return; }

        // distant mountains, lost in the night haze
        if (baseLevel > 0.01) {
            c.save();
            c.filter = 'blur(1.5px)';
            hillPath(c, function (i) { return back[i] * baseLevel; });
            var bg = c.createLinearGradient(0, H - top * 1.3, 0, H);
            bg.addColorStop(0, 'rgba(58,68,88,' + (0.55 * baseLevel) + ')');
            bg.addColorStop(0.5, 'rgba(30,36,48,' + (0.7 * baseLevel) + ')');
            bg.addColorStop(1, 'rgba(12,14,20,' + (0.85 * baseLevel) + ')');
            c.fillStyle = bg;
            c.fill();
            c.restore();
            // thin mist lying on the far ridge
            var mist = c.createLinearGradient(0, H - top * 1.15, 0, H - top * 0.45);
            mist.addColorStop(0, 'rgba(120,135,165,0)');
            mist.addColorStop(0.55, 'rgba(120,135,165,' + (0.10 * baseLevel) + ')');
            mist.addColorStop(1, 'rgba(120,135,165,0)');
            c.fillStyle = mist;
            c.fillRect(0, H - top * 1.15, W, top * 0.7);
        }

        // front snow: each column lit by its slope (moonlight from the upper left), smoothed
        var lx = -0.55, ly = -0.83, bright = new Array(n);
        for (var i = 0; i < n; i++) {
            var sl = (totalAt(Math.min(n - 1, i + 3)) - totalAt(Math.max(0, i - 3))) / (6 * GCOL);
            var nl = Math.sqrt(sl * sl + 1);
            bright[i] = Math.max(0, Math.min(1, 0.42 + ((sl * lx - ly) / nl) * 0.5));
        }
        for (var pass = 0; pass < 3; pass++) {
            for (var q = 1; q < n - 1; q++) { bright[q] = (bright[q - 1] + bright[q] * 2 + bright[q + 1]) / 4; }
        }
        c.save();
        hillPath(c, totalAt);
        c.clip();
        // body of the snow: one even tone
        c.fillStyle = 'rgb(128,140,166)';
        c.fillRect(0, H - top - 2, W, top + 2);
        // light from the slope shows only near the surface and fades with depth
        var STRIPS = 8, STRIP_H = 9;
        for (var i2 = 0; i2 < n; i2++) {
            var h = totalAt(i2);
            if (h < 0.3) { continue; }
            var bb = bright[i2];
            c.fillStyle = 'rgb(' + Math.round(78 + bb * 118) + ',' + Math.round(88 + bb * 120) + ',' + Math.round(112 + bb * 116) + ')';
            for (var st = 0; st < STRIPS; st++) {
                c.globalAlpha = 1 - st / STRIPS;
                c.fillRect(i2 * GCOL - GCOL / 2, H - h - 2 + st * STRIP_H, GCOL + 1, STRIP_H + (st ? 0 : 2));
            }
        }
        c.globalAlpha = 1;
        // deeper snow lies in shadow: darken smoothly towards the bottom
        c.globalCompositeOperation = 'multiply';
        var dg = c.createLinearGradient(0, H - top, 0, H);
        dg.addColorStop(0, 'rgb(255,255,255)');
        dg.addColorStop(0.5, 'rgb(200,205,222)');
        dg.addColorStop(1, 'rgb(105,112,140)');
        c.fillStyle = dg;
        c.fillRect(0, H - top - 2, W, top + 2);
        c.globalCompositeOperation = 'source-over';
        // a soft lighter skin just under the crest (fresh powder)
        hillPath(c, totalAt);
        c.save();
        c.clip();
        c.lineWidth = 10;
        c.strokeStyle = 'rgba(215,225,245,0.10)';
        c.filter = 'blur(4px)';
        c.beginPath();
        for (var k2 = 0; k2 < n; k2++) { var yy2 = H - totalAt(k2) + 4; if (k2) { c.lineTo(k2 * GCOL, yy2); } else { c.moveTo(0, yy2); } }
        c.stroke();
        c.restore();
        // powder grain
        if (!grain) { grain = makeGrain(); }
        c.globalAlpha = 0.55;
        c.fillStyle = c.createPattern(grain, 'repeat');
        c.fillRect(0, H - top - 4, W, top + 4);
        c.globalAlpha = 1;
        // warm pool of light from the lamp
        if (isLit() && shade) {
            var sr = shade.getBoundingClientRect();
            var cx = sr.left + sr.width / 2, cy = sr.bottom + 40;
            var lg = c.createRadialGradient(cx, cy + 120, 20, cx, cy + 120, 520);
            lg.addColorStop(0, 'rgba(255,205,130,0.55)');
            lg.addColorStop(0.45, 'rgba(255,190,110,0.2)');
            lg.addColorStop(1, 'rgba(255,190,110,0)');
            c.globalCompositeOperation = 'soft-light';
            c.fillStyle = lg;
            c.fillRect(cx - 520, H - top - 10, 1040, top + 10);
            c.globalCompositeOperation = 'lighter';
            var lg2 = c.createRadialGradient(cx, cy + 120, 10, cx, cy + 120, 380);
            lg2.addColorStop(0, 'rgba(120,85,40,0.35)');
            lg2.addColorStop(1, 'rgba(120,85,40,0)');
            c.fillStyle = lg2;
            c.fillRect(cx - 380, H - top - 10, 760, top + 10);
            c.globalCompositeOperation = 'source-over';
        }
        c.restore();

        // the crest catches a little light: brighter only where it faces the light
        c.save();
        c.lineWidth = 1;
        for (var e = 1; e < n; e++) {
            var se = (totalAt(e) - totalAt(e - 1)) / GCOL;
            var a = Math.max(0, Math.min(0.55, 0.15 - se * 1.2)) * Math.min(1, totalAt(e) / 8);
            if (a < 0.03) { continue; }
            c.strokeStyle = 'rgba(225,235,250,' + a + ')';
            c.beginPath();
            c.moveTo((e - 1) * GCOL, H - totalAt(e - 1) + 0.5);
            c.lineTo(e * GCOL, H - totalAt(e) + 0.5);
            c.stroke();
        }
        c.restore();
    }

    function drawGround(now) {
        var any = baseLevel > 0.01;
        for (var k = 0; !any && k < ground.length; k++) { if (ground[k] > 0.3) { any = true; } }
        if (!any) { return; }
        var lit = isLit();
        if (snowDirty || lit !== lastLit || ++renderTick % 6 === 0) {
            renderHills(); snowDirty = false; lastLit = lit;
        }
        ctx.drawImage(snowCv, 0, 0, W, H);
        // tiny glints: real snow glitters in single points, not stars
        if (baseLevel > 0.3) {
            sparkles.forEach(function (sp) {
                if (sp.i >= ground.length) { return; }
                sp.ph += sp.sp;
                var a = Math.pow(Math.max(0, Math.sin(sp.ph)), 8) * baseLevel;
                if (a < 0.05) { return; }
                var x = sp.i * GCOL + sp.ox, y = H - totalAt(sp.i) + sp.d;
                if (y > H - 2) { return; }
                ctx.fillStyle = lit && Math.abs(x - W * 0.3) < 400 ? 'rgba(255,236,200,' + a + ')' : 'rgba(225,238,255,' + a + ')';
                ctx.fillRect(x, y, 1.3, 1.3);
            });
        }
    }

    /* snow sliding down the hills: a little slab runs down a slope with a powder trail */
    var hillSlides = [];
    function startHillSlide() {
        for (var tries = 0; tries < 30; tries++) {
            var i = 3 + Math.floor(Math.random() * (ground.length - 6));
            var slope = totalAt(i) - totalAt(i + 3);
            if (Math.abs(slope) > 4) { hillSlides.push({ x: i * GCOL, dir: slope > 0 ? 1 : -1, v: 0.4, life: 1 }); return; }
        }
    }
    function drawHillSlides(dt) {
        for (var h = hillSlides.length - 1; h >= 0; h--) {
            var hs = hillSlides[h];
            var i = Math.floor(hs.x / GCOL), j = i + hs.dir;
            if (i < 1 || j < 1 || j >= ground.length - 1) { hillSlides.splice(h, 1); continue; }
            var drop = totalAt(i) - totalAt(j);
            hs.v = Math.max(0, hs.v + drop * 0.02 * dt - 0.01 * dt);
            hs.x += hs.dir * hs.v * dt;
            if (hs.v <= 0.02) { hs.life -= 0.03 * dt; }
            if (hs.life <= 0) { hillSlides.splice(h, 1); continue; }
            var y = H - groundAt(hs.x);
            ctx.beginPath();
            ctx.ellipse(hs.x, y - 2.5, 7, 3, hs.dir * -0.3, 0, Math.PI * 2);
            ctx.fillStyle = 'rgba(205,215,232,' + (0.85 * hs.life) + ')';
            ctx.fill();
            snowDirty = true;
            if (Math.random() < 0.6) { splashes.push({ x: hs.x - hs.dir * 4, y: y - 3, vx: -hs.dir * rand(0.2, 1), vy: rand(-1.2, -0.3), life: 0.8, ring: false, snow: true }); }
        }
    }

    /* ---------------- things snow can sit on ---------------- */
    // kind 'dome' = lamp shade / umbrella (thin cap, slides off quickly)
    // kind 'rect' = cards (flat top, can hold more)
    var obstacles = [];
    function addObstacle(el, kind, needsLit, maxCap) {
        if (el) { obstacles.push({ el: el, kind: kind, needsLit: needsLit, maxCap: maxCap, cols: null, rect: null, spill: [0, 0] }); }
    }
    addObstacle(shade, 'dome', false, 9);
    addObstacle(panel, 'rect', true, 14);
    Array.prototype.forEach.call(document.querySelectorAll('.cs-tile'), function (el) { addObstacle(el, 'rect', true, 8); });

    var OCOL = 3;
    function refreshObstacles() {
        obstacles.forEach(function (o) {
            var visible = !o.needsLit || isLit();
            var r = o.el.getBoundingClientRect();
            if (!visible || r.width < 4) {
                if (o.cols) { slideAll(o); }
                o.rect = null;
                return;
            }
            o.rect = r;
            var n = Math.max(2, Math.floor(r.width / OCOL));
            if (!o.cols || o.cols.length !== n) { o.cols = new Array(n).fill(0); }
        });
    }

    // top surface of an obstacle at x (page px), or null
    function surfaceY(o, x) {
        var r = o.rect;
        if (!r || x < r.left || x > r.right) { return null; }
        if (o.kind === 'dome') {
            // the shade's top is an ellipse: border-radius 214/130 on a 214px wide shade
            var a = r.width / 2, dx = (x - (r.left + a)) / a, ry = Math.min(r.height, r.width * 0.3037);
            return r.top + ry * (1 - Math.sqrt(Math.max(0, 1 - dx * dx)));
        }
        return r.top;
    }

    function capAt(o, x) {
        if (!o.cols) { return 0; }
        var i = Math.floor((x - o.rect.left) / OCOL);
        return (i >= 0 && i < o.cols.length) ? o.cols[i] : 0;
    }

    // how much snow a column can hold: less near the edges, much less on a curved dome
    function capacity(o, i) {
        var n = o.cols.length, t = (i + 0.5) / n, edge = Math.abs(t - 0.5) * 2;
        if (o.kind === 'dome') { return o.maxCap * Math.max(0.3, 1 - Math.pow(edge, 2.2)); }
        return o.maxCap * Math.max(0.55, Math.min(1, (1 - edge) * 5));
    }

    function addCap(o, x, amt) {
        var i = Math.floor((x - o.rect.left) / OCOL);
        if (i >= 0 && i < o.cols.length) { o.cols[i] += amt; }
    }

    // excess snow creeps outward; at the edge it falls off as clumps
    function settleObstacle(o) {
        if (!o.cols || !o.rect) { return; }
        var c = o.cols, n = c.length, mid = (n - 1) / 2;
        for (var i = 0; i < n; i++) {
            var cap = capacity(o, i);
            if (c[i] > cap) {
                var ex = (c[i] - cap) * 0.2;
                c[i] -= ex;
                var j = i < mid ? i - 1 : i + 1;
                if (j < 0 || j >= n) {
                    // collect what reaches the edge and let it drop as one clump
                    var side = j < 0 ? 0 : 1;
                    o.spill[side] += ex;
                    if (o.spill[side] > 7) {
                        spawnClump(o.rect.left + (side ? o.rect.width : 0), surfaceY(o, o.rect.left + (side ? o.rect.width - 1 : 1)), side ? 1 : -1, o.spill[side]);
                        o.spill[side] = 0;
                    }
                }
                else { c[j] += ex; }
            }
        }
        for (var k = 0; k < n - 1; k++) {
            var d = c[k] - c[k + 1];
            if (Math.abs(d) > 0.8) { var m = (Math.abs(d) - 0.8) * 0.3 * Math.sign(d); c[k] -= m; c[k + 1] += m; }
        }
    }

    // a big slab slides off one side (the "sliding snow")
    function slideEvent(o) {
        if (!o.cols || !o.rect) { return; }
        var c = o.cols, n = c.length, left = Math.random() < 0.5;
        var from = left ? 0 : Math.floor(n * 0.45), to = left ? Math.ceil(n * 0.55) : n;
        var dir = left ? -1 : 1;
        for (var i = from; i < to; i++) {
            if (c[i] < 0.6) { continue; }
            var x = o.rect.left + i * OCOL;
            slides.push({ x: x, y: surfaceY(o, x) - c[i] / 2, h: c[i], dir: dir, v: rand(0.6, 1.2), o: o, edge: left ? o.rect.left : o.rect.right });
            c[i] *= 0.1;
        }
    }
    function slideAll(o) {
        if (!o.cols || !o.rect) { o.cols = null; return; }
        for (var i = 0; i < o.cols.length; i++) {
            if (o.cols[i] > 0.5) { spawnClump(o.rect.left + i * OCOL, surfaceY(o, o.rect.left + i * OCOL), 0, o.cols[i]); }
        }
        o.cols = null;
    }

    function capMass(o) {
        if (!o.cols) { return 0; }
        var s = 0; for (var i = 0; i < o.cols.length; i++) { s += o.cols[i]; } return s / o.cols.length;
    }

    function drawCaps() {
        obstacles.forEach(function (o) {
            if (!o.cols || !o.rect || capMass(o) < 0.15) { return; }
            var r = o.rect, c = o.cols, n = c.length;
            ctx.save();
            ctx.beginPath();
            var first = true;
            for (var i = 0; i < n; i++) {
                var x = r.left + i * OCOL + OCOL / 2, sy = surfaceY(o, x);
                if (first) { ctx.moveTo(x, sy); first = false; }
                ctx.lineTo(x, sy - c[i]);
            }
            for (var j = n - 1; j >= 0; j--) {
                var x2 = r.left + j * OCOL + OCOL / 2;
                ctx.lineTo(x2, surfaceY(o, x2) + Math.min(o.kind === 'rect' ? 1.5 : 0.5, c[j]));
            }
            ctx.closePath();
            ctx.fillStyle = 'rgba(246,249,255,0.96)';
            ctx.shadowColor = 'rgba(200,220,255,0.4)';
            ctx.shadowBlur = 6;
            ctx.fill();
            ctx.restore();
        });
    }

    /* ---------------- particles ---------------- */
    var flakes = [], drops = [], splashes = [], clumps = [], slides = [], bolts = [];
    var wind = 0, windTarget = 0;

    function newFlake(top) {
        var z = Math.random();                 // depth: 0 far, 1 near
        return {
            x: rand(-50, W + 50), y: top ? rand(-H, 0) : -10,
            r: 0.8 + z * 2.6, vy: 0.35 + z * 1.1, z: z,
            ph: rand(0, Math.PI * 2), sw: rand(0.4, 1.2),
            a: 0.35 + z * 0.6
        };
    }

    function newDrop(top) {
        var z = Math.random();
        return { x: rand(-100, W + 100), y: top ? rand(-H, 0) : rand(-60, -10), len: 12 + z * 16, vy: 13 + z * 9, z: z, a: 0.18 + z * 0.32 };
    }

    function spawnClump(x, y, dir, size) {
        if (y == null) { return; }
        var n = Math.min(6, Math.max(1, Math.round(size / 2)));
        for (var i = 0; i < n; i++) {
            clumps.push({ x: x + rand(-3, 3), y: y + rand(-3, 1), vx: dir * rand(0.3, 1.2) + rand(-0.3, 0.3), vy: rand(-0.4, 0.3), r: rand(1.4, 3.2) });
        }
    }

    function splash(x, y, big) {
        var n = big ? 4 : 2;
        for (var i = 0; i < n; i++) {
            splashes.push({ x: x, y: y, vx: rand(-1.6, 1.6), vy: rand(-2.6, -1), life: 1, ring: false });
        }
        if (Math.random() < 0.35) { splashes.push({ x: x, y: y, life: 1, ring: true, rw: rand(4, 9) }); }
    }

    /* ---------------- lightning ---------------- */
    function makeBolt(x0, y0, x1, y1, spread, depth) {
        var pts = [{ x: x0, y: y0 }, { x: x1, y: y1 }];
        for (var k = 0; k < 7; k++) {
            var np = [pts[0]];
            for (var i = 0; i < pts.length - 1; i++) {
                var a = pts[i], b = pts[i + 1];
                np.push({ x: (a.x + b.x) / 2 + rand(-spread, spread), y: (a.y + b.y) / 2 + rand(-spread * 0.25, spread * 0.25) });
                np.push(b);
            }
            pts = np; spread *= 0.55;
        }
        var branches = [];
        if (depth < 2) {
            for (var j = 0; j < 3; j++) {
                var p = pts[Math.floor(rand(0.2, 0.8) * pts.length)];
                var len = rand(60, 180) / (depth + 1);
                branches.push(makeBolt(p.x, p.y, p.x + rand(-len, len), p.y + len * rand(0.6, 1.2), 40 / (depth + 1), depth + 1));
            }
        }
        return { pts: pts, branches: branches, w: depth ? 1.2 / depth : 2.6 };
    }

    function strike() {
        var x0 = rand(W * 0.1, W * 0.9);
        bolts.push({ b: makeBolt(x0, -10, x0 + rand(-160, 160), H - rand(40, H * 0.35), 120, 0), t: 0 });
        if (flashEl) {
            flashEl.classList.remove('go');
            void flashEl.offsetWidth;
            flashEl.classList.add('go');
        }
        if (rabbit) {
            rabbit.classList.add('flinch');
            setTimeout(function () { rabbit.classList.remove('flinch'); }, 900);
        }
    }

    function drawBoltPath(bp, alpha) {
        ctx.beginPath();
        ctx.moveTo(bp.pts[0].x, bp.pts[0].y);
        for (var i = 1; i < bp.pts.length; i++) { ctx.lineTo(bp.pts[i].x, bp.pts[i].y); }
        ctx.strokeStyle = 'rgba(190,215,255,' + (alpha * 0.55) + ')';
        ctx.lineWidth = bp.w * 4;
        ctx.shadowColor = 'rgba(150,190,255,0.95)';
        ctx.shadowBlur = 28;
        ctx.stroke();
        ctx.strokeStyle = 'rgba(255,255,255,' + alpha + ')';
        ctx.lineWidth = bp.w;
        ctx.shadowBlur = 8;
        ctx.stroke();
        bp.branches.forEach(function (b) { drawBoltPath(b, alpha * 0.75); });
    }

    /* ---------------- scene control ---------------- */
    var scene = null, intensity = { snow: 0, rain: 0 };
    var nextStrike = 0, nextSlide = 0, rabbitTimer = null;
    // switching: the old scene fades out completely, everything is cleared,
    // and only then the new scene fades in, so the two never mix
    var fade = 0, pending = null, burst = true;

    function clearWeather() {
        flakes.length = 0; drops.length = 0; splashes.length = 0; clumps.length = 0;
        slides.length = 0; bolts.length = 0; hillSlides.length = 0;
        for (var i = 0; i < ground.length; i++) { ground[i] = 0; }
        obstacles.forEach(function (o) { o.cols = null; o.spill = [0, 0]; });
        snowDirty = true;
    }

    function sceneNow() { return SCENES[Math.floor(Date.now() / SCENE_MS) % SCENES.length]; }

    function setScene(s) {
        if (s === scene) { return; }
        scene = s;
        stage.classList.toggle('weather-snow', s === 'snow');
        stage.classList.toggle('weather-rain', s === 'rain');
        if (chip) {
            chip.classList.remove('snow', 'rain');
            chip.classList.add(s);
            if (chipIcon) { chipIcon.className = 'bx ' + (s === 'snow' ? 'bx-cloud-snow' : 'bx-cloud-lightning'); }
            if (chipName) { chipName.textContent = s === 'snow' ? 'Snowfall' : 'Rain storm'; }
        }
        clearTimeout(rabbitTimer);
        if (rabbit) {
            if (s === 'rain') { rabbitTimer = setTimeout(function () { rabbit.classList.add('show'); }, 600); }
            else { rabbit.classList.remove('show'); }
        }
        intensity.snow = s === 'snow' ? 1 : 0;
        intensity.rain = s === 'rain' ? 1 : 0;
        baseLevel = s === 'snow' ? 1 : 0;
        burst = true;
        if (s === 'rain') { nextStrike = performance.now() + rand(3500, 6000); }
        if (s === 'snow') { nextSlide = performance.now() + rand(15000, 22000); }
    }

    function updateChip() {
        if (!chipTime) { return; }
        var left = SCENE_MS - (Date.now() % SCENE_MS);
        var sec = Math.ceil(left / 1000), m = Math.floor(sec / 60), ss = sec % 60;
        chipTime.textContent = m + ':' + (ss < 10 ? '0' : '') + ss;
    }

    /* ---------------- main loop ---------------- */
    var last = performance.now(), lastObs = 0, lastChip = 0;
    var MAX_FLAKES = 200, MAX_DROPS = 300;

    function tick(now) {
        var dt = Math.min(3, (now - last) / 16.67);   // 1 = one 60fps frame
        last = now;

        if (now - lastChip > 500) {
            var want = sceneNow();
            if (want !== scene && !pending) {
                pending = want;
                if (rabbit) { rabbit.classList.remove('show'); }
                if (flashEl) { flashEl.classList.remove('go'); }
            }
            updateChip(); lastChip = now;
        }
        if (now - lastObs > 400) { refreshObstacles(); lastObs = now; }

        if (pending) {
            fade = Math.max(0, fade - 0.022 * dt);           // about 0.8 s to fade out
            if (fade === 0) { clearWeather(); setScene(pending); pending = null; }
        } else {
            fade = Math.min(1, fade + 0.02 * dt);            // about 0.8 s to fade in
        }

        // gusty wind
        if (Math.random() < 0.004 * dt) { windTarget = rand(-0.9, 1.3); }
        wind += (windTarget - wind) * 0.01 * dt;

        ctx.clearRect(0, 0, W, H);
        ctx.globalAlpha = fade;
        var lampX = null, lampY = null;
        if (shade && isLit()) { var sr = shade.getBoundingClientRect(); lampX = sr.left + sr.width / 2; lampY = sr.bottom; }

        /* ---- snow ---- */
        var wantFlakes = Math.round(MAX_FLAKES * intensity.snow);
        while (flakes.length < wantFlakes) { var nf = newFlake(true); if (burst) { nf.y = rand(-40, H); } flakes.push(nf); }
        for (var i = flakes.length - 1; i >= 0; i--) {
            var f = flakes[i];
            f.ph += 0.02 * dt;
            f.x += (Math.sin(f.ph) * f.sw * 0.5 + wind * (0.4 + f.z)) * dt;
            f.y += f.vy * dt;
            var landed = false;
            if (f.z > 0.35) {
                for (var k = 0; k < obstacles.length; k++) {
                    var o = obstacles[k];
                    if (!o.cols || !o.rect) { continue; }
                    var sy = surfaceY(o, f.x);
                    if (sy != null && f.y >= sy - capAt(o, f.x) && f.y <= sy + 6) { addCap(o, f.x, f.r * 0.3); landed = true; break; }
                }
            }
            if (!landed && f.y >= H - groundAt(f.x)) { addGround(f.x, f.r * 0.32 * (0.4 + f.z)); landed = true; }
            if (landed || f.x < -80 || f.x > W + 80) {
                if (flakes.length > wantFlakes) { flakes.splice(i, 1); } else { flakes[i] = newFlake(false); }
                continue;
            }
            var a = f.a;
            if (lampX !== null) {
                var dx = f.x - lampX, dy = f.y - lampY, d2 = dx * dx + dy * dy;
                if (d2 < 90000) { a = Math.min(1, a + (1 - d2 / 90000) * 0.6); }
            }
            if (f.z > 0.82) {
                // close to the eye: bigger, soft and a little out of focus
                var rr = f.r * 2.2, fg = ctx.createRadialGradient(f.x, f.y, 0, f.x, f.y, rr);
                fg.addColorStop(0, 'rgba(240,246,255,' + a * 0.85 + ')');
                fg.addColorStop(0.45, 'rgba(240,246,255,' + a * 0.45 + ')');
                fg.addColorStop(1, 'rgba(240,246,255,0)');
                ctx.fillStyle = fg;
                ctx.fillRect(f.x - rr, f.y - rr, rr * 2, rr * 2);
            } else {
                ctx.beginPath();
                ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
                ctx.fillStyle = 'rgba(228,236,250,' + a * (0.55 + f.z * 0.45) + ')';
                ctx.fill();
            }
        }

        /* ---- rain ---- */
        var wantDrops = Math.round(MAX_DROPS * intensity.rain);
        while (drops.length < wantDrops) { var nd = newDrop(true); if (burst) { nd.y = rand(-60, H); } drops.push(nd); }
        burst = false;
        // the lamp shade is the rabbit's umbrella
        var umb = (scene === 'rain' && shade) ? shade.getBoundingClientRect() : null;
        var slant = 0.18 + wind * 0.08;
        ctx.lineCap = 'round';
        for (var d = drops.length - 1; d >= 0; d--) {
            var p = drops[d];
            p.y += p.vy * dt;
            p.x += p.vy * slant * dt;
            var hitY = H - groundAt(p.x) - rand(0, 6), hit = false;
            if (umb && p.x > umb.left + 4 && p.x < umb.right - 4) {
                var ua = umb.width / 2, ux = (p.x - (umb.left + ua)) / ua;
                var uy = umb.top + Math.min(umb.height, umb.width * 0.3037) * (1 - Math.sqrt(Math.max(0, 1 - ux * ux)));
                if (p.y >= uy && p.y < uy + 30) { hitY = uy; hit = true; }
            }
            if (!hit && p.z > 0.4) {
                for (var q = 0; q < obstacles.length; q++) {
                    var ob = obstacles[q];
                    if (!ob.rect || ob.el !== shade && ob.el !== panel) { continue; }
                    var oy = surfaceY(ob, p.x);
                    if (oy != null && p.y >= oy && p.y < oy + 25) { hitY = oy; hit = true; break; }
                }
            }
            if (hit || p.y >= hitY) {
                if (p.z > 0.25) { splash(p.x, hitY, hit); }
                if (drops.length > wantDrops) { drops.splice(d, 1); } else { drops[d] = newDrop(false); }
                continue;
            }
            var ra = p.a;
            if (lampX !== null) {
                var ddx = p.x - lampX, ddy = p.y - lampY, dd2 = ddx * ddx + ddy * ddy;
                if (dd2 < 110000) { ra = Math.min(0.9, ra + (1 - dd2 / 110000) * 0.45); }
            }
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(p.x - p.len * slant, p.y - p.len);
            ctx.strokeStyle = (lampX !== null && ra > p.a + 0.05) ? 'rgba(255,230,180,' + ra + ')' : 'rgba(176,198,230,' + ra + ')';
            ctx.lineWidth = 0.6 + p.z * 0.9;
            ctx.stroke();
        }
        // drips off the rim of the shade
        if (umb && Math.random() < 0.3 * dt) {
            var side = Math.random() < 0.5 ? umb.left + rand(1, 6) : umb.right - rand(1, 6);
            drops.push({ x: side, y: umb.bottom - 1, len: 6, vy: 5, z: 0.9, a: 0.55 });
        }

        // splashes and ripples
        for (var s = splashes.length - 1; s >= 0; s--) {
            var sp = splashes[s];
            sp.life -= 0.05 * dt;
            if (sp.life <= 0) { splashes.splice(s, 1); continue; }
            if (sp.ring) {
                ctx.beginPath();
                ctx.ellipse(sp.x, sp.y, sp.rw * (1.4 - sp.life), sp.rw * 0.3 * (1.4 - sp.life), 0, 0, Math.PI * 2);
                ctx.strokeStyle = 'rgba(176,198,230,' + sp.life * 0.4 + ')';
                ctx.lineWidth = 0.8;
                ctx.stroke();
            } else {
                sp.vy += 0.18 * dt; sp.x += sp.vx * dt; sp.y += sp.vy * dt;
                ctx.fillStyle = sp.snow ? 'rgba(215,225,240,' + sp.life * 0.7 + ')' : 'rgba(190,210,240,' + sp.life * 0.7 + ')';
                ctx.fillRect(sp.x, sp.y, sp.snow ? 2 : 1.4, sp.snow ? 2 : 1.4);
            }
        }

        // lightning
        if (scene === 'rain' && intensity.rain > 0.5 && now > nextStrike) {
            strike();
            if (Math.random() < 0.35) { setTimeout(strike, rand(180, 420)); }
            nextStrike = now + rand(6000, 14000);
        }
        for (var b = bolts.length - 1; b >= 0; b--) {
            var bo = bolts[b];
            bo.t += dt;
            var alpha = bo.t < 4 ? 1 : bo.t < 7 ? 0.25 : bo.t < 10 ? 0.9 : Math.max(0, 1 - (bo.t - 10) / 14);
            if (alpha <= 0) { bolts.splice(b, 1); continue; }
            ctx.save();
            drawBoltPath(bo.b, alpha);
            ctx.restore();
        }

        /* ---- snow on things, sliding slabs and falling clumps ---- */
        obstacles.forEach(settleObstacle);
        if (scene === 'snow' && now > nextSlide) {
            var heavy = obstacles.filter(function (o) { return capMass(o) > o.maxCap * 0.35; });
            if (heavy.length) { slideEvent(heavy[Math.floor(Math.random() * heavy.length)]); }
            nextSlide = now + rand(14000, 24000);
        }
        for (var sl = slides.length - 1; sl >= 0; sl--) {
            var sd = slides[sl];
            sd.v += 0.05 * dt;
            sd.x += sd.dir * sd.v * dt;
            var syy = sd.o.rect ? surfaceY(sd.o, sd.x) : null;
            if (syy == null || (sd.dir < 0 ? sd.x <= sd.edge : sd.x >= sd.edge)) {
                spawnClump(sd.x, (syy == null ? sd.y : syy) - sd.h / 2, sd.dir, sd.h * 1.4);
                slides.splice(sl, 1); continue;
            }
            sd.y = syy - sd.h / 2;
            ctx.beginPath();
            ctx.ellipse(sd.x, sd.y, OCOL, sd.h / 2 + 0.5, 0, 0, Math.PI * 2);
            ctx.fillStyle = 'rgba(246,249,255,0.95)';
            ctx.fill();
        }
        for (var c = clumps.length - 1; c >= 0; c--) {
            var cl = clumps[c];
            cl.vy += 0.12 * dt; cl.vx *= 0.99; cl.x += cl.vx * dt; cl.y += cl.vy * dt;
            if (cl.y >= H - groundAt(cl.x)) { addGround(cl.x, cl.r * 0.8); clumps.splice(c, 1); continue; }
            ctx.beginPath();
            ctx.arc(cl.x, cl.y, cl.r, 0, Math.PI * 2);
            ctx.fillStyle = 'rgba(248,250,255,0.95)';
            ctx.fill();
        }

        if (scene === 'snow' && !pending && Math.random() < 0.004 * dt) { startHillSlide(); }
        slumpGround();
        drawGround(now);
        drawHillSlides(dt);
        drawCaps();
        ctx.globalAlpha = 1;

        requestAnimationFrame(tick);
    }

    window.addEventListener('resize', resize);
    resize();
    setScene(sceneNow());                           // snow hills / rabbit are there from page load
    updateChip();
    requestAnimationFrame(tick);
})();
