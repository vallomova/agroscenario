async function bootCropModel() {
    const root = document.getElementById("crop-3d-viewer");
    const stage = document.getElementById("crop-model-stage");
    const fallback = document.getElementById("crop-model-fallback");
    if (!root || !stage) return;

    const THREE = await import("three");
    const controlsModule = await import("three/addons/controls/OrbitControls.js");
    const OrbitControls = controlsModule.OrbitControls;

    const canvasWidth = Math.max(stage.clientWidth, 320);
    const canvasHeight = Math.max(stage.clientHeight, 330);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#e9e9dc");

    const camera = new THREE.PerspectiveCamera(37, canvasWidth / canvasHeight, 0.1, 100);
    const defaultCamera = new THREE.Vector3(4.7, 3.5, 6.8);
    camera.position.copy(defaultCamera);

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(canvasWidth, canvasHeight);
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.12;
    renderer.domElement.setAttribute("aria-label", "Интерактивная трёхмерная модель сельскохозяйственной культуры");
    renderer.domElement.setAttribute("role", "img");
    stage.insertBefore(renderer.domElement, fallback || null);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.075;
    controls.minDistance = 4.5;
    controls.maxDistance = 10.5;
    controls.maxPolarAngle = Math.PI * 0.88;
    controls.target.set(0, 1.0, 0);
    controls.update();

    scene.add(new THREE.HemisphereLight(0xfaf8ec, 0x69735d, 2.1));
    const keyLight = new THREE.DirectionalLight(0xfff5dc, 2.6);
    keyLight.position.set(4.5, 7, 5);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.set(1024, 1024);
    scene.add(keyLight);
    const fillLight = new THREE.DirectionalLight(0xdce7d4, 1.0);
    fillLight.position.set(-4, 3, -3);
    scene.add(fillLight);

    const modelGroup = new THREE.Group();
    scene.add(modelGroup);

    const cropName = document.getElementById("crop-model-crop-name");
    const cropPotential = document.getElementById("crop-3d-potential");
    const partTitle = document.getElementById("crop-model-part-title");
    const partDescription = document.getElementById("crop-model-part-description");
    const resetButton = document.getElementById("crop-model-reset");
    const soilToggleButton = document.getElementById("crop-model-soil-toggle");
    let soilVisible = true;
    let soilParts = [];
    const format = new Intl.NumberFormat("ru-RU", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });

    const partInfo = {
        soil: {
            title: "Почвенный горизонт",
            description: "Полупрозрачный срез помогает рассмотреть подземную часть растения. Глубина и форма слоя условны."
        },
        roots: {
            title: "Корневая система",
            description: "Корни показаны схематично. Геометрия модели не используется для вычисления массы остатков или глубины корнеобитания."
        },
        stem: {
            title: "Стебель и солома",
            description: "Стеблевая часть помогает представить надземные остатки после уборки. Модель не задаёт их фактическую массу."
        },
        leaves: {
            title: "Листья",
            description: "Листья показаны для узнаваемости культуры и демонстрации строения растения. Их размеры на модели условны."
        },
        flower: {
            title: "Соцветие и плоды",
            description: "Соцветия, колосья и стручки помогают различить культуры. Их наличие на модели не означает, что урожай включён в оценку остатков."
        }
    };

    const cropDescriptions = {
        wheat: "Злаковое растение с узкими листьями и колосом.",
        sunflower: "Растение с высоким стеблем, широкими листьями и крупным соцветием.",
        soy: "Ветвистое растение с тройчатыми листьями и бобами.",
        rapeseed: "Ветвистое растение с жёлтыми цветками и стручками."
    };

    const materials = {
        stem: new THREE.MeshStandardMaterial({ color: "#788367", roughness: 0.82 }),
        leaf: new THREE.MeshStandardMaterial({ color: "#71845e", roughness: 0.78, side: THREE.DoubleSide }),
        leafLight: new THREE.MeshStandardMaterial({ color: "#91a06f", roughness: 0.78, side: THREE.DoubleSide }),
        wheat: new THREE.MeshStandardMaterial({ color: "#bd9858", roughness: 0.88 }),
        gold: new THREE.MeshStandardMaterial({ color: "#d8ad4c", roughness: 0.8 }),
        seed: new THREE.MeshStandardMaterial({ color: "#9c7846", roughness: 0.85 }),
        flower: new THREE.MeshStandardMaterial({ color: "#e3bd51", roughness: 0.72 }),
        soil: new THREE.MeshStandardMaterial({ color: "#9a805e", transparent: true, opacity: 0.44, side: THREE.DoubleSide, depthWrite: false, roughness: 1 }),
        soilTop: new THREE.MeshStandardMaterial({ color: "#c2af8b", roughness: 1, side: THREE.DoubleSide, transparent: true, opacity: 0.48, depthWrite: false }),
        root: new THREE.MeshStandardMaterial({ color: "#b59a72", roughness: 1 })
    };

    function tag(mesh, part) {
        mesh.userData.partInfo = partInfo[part] || partInfo.stem;
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        modelGroup.add(mesh);
        return mesh;
    }

    function cylinder(x, z, height, radius, part = "stem", material = materials.stem) {
        const mesh = new THREE.Mesh(
            new THREE.CylinderGeometry(radius * 0.72, radius, height, 10),
            material
        );
        mesh.position.set(x, height / 2, z);
        return tag(mesh, part);
    }

    function ellipsoid(x, y, z, scale, material, part) {
        const mesh = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 10), material);
        mesh.position.set(x, y, z);
        mesh.scale.set(scale[0], scale[1], scale[2]);
        return tag(mesh, part);
    }

    function leaf(x, y, z, length, angle, material = materials.leaf) {
        const mesh = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 10), material);
        mesh.position.set(
            x + Math.cos(angle) * length * 0.44,
            y + Math.sin(angle) * length * 0.44,
            z
        );
        mesh.scale.set(length * 0.52, length * 0.17, 0.045);
        mesh.rotation.z = angle;
        mesh.rotation.y = 0.12;
        return tag(mesh, "leaves");
    }

    function tube(points, radius, material, part = "roots") {
        const curve = new THREE.CatmullRomCurve3(
            points.map((point) => new THREE.Vector3(point[0], point[1], point[2]))
        );
        const mesh = new THREE.Mesh(new THREE.TubeGeometry(curve, 22, radius, 6, false), material);
        return tag(mesh, part);
    }

    function addRoots(seed = 1) {
        tube([[0, -0.02, 0], [0.02, -0.22, 0], [-0.02, -0.48, 0.02], [0.03, -0.78, 0]], 0.035, materials.root);
        for (let i = 0; i < 9; i += 1) {
            const angle = i * Math.PI * 2 / 9 + seed * 0.13;
            const dx = Math.cos(angle);
            const dz = Math.sin(angle);
            tube([
                [0, -0.12, 0],
                [dx * 0.22, -0.30, dz * 0.22],
                [dx * (0.50 + (i % 3) * 0.08), -0.50, dz * (0.42 + (i % 2) * 0.08)],
                [dx * (0.72 + (i % 2) * 0.08), -0.70, dz * 0.58]
            ], 0.012, materials.root);
        }
    }

    function addSoil() {
        const slab = new THREE.Mesh(new THREE.BoxGeometry(4.4, 0.68, 3.0), materials.soil);
        slab.position.y = -0.35;
        soilParts.push(tag(slab, "soil"));

        const surface = new THREE.Mesh(new THREE.PlaneGeometry(4.4, 3.0), materials.soilTop);
        surface.rotation.x = -Math.PI / 2;
        surface.position.y = -0.006;
        surface.userData.partInfo = partInfo.soil;
        modelGroup.add(surface);
        soilParts.push(surface);

        const grid = new THREE.GridHelper(4.2, 12, 0x9e967c, 0xb7ad91);
        grid.position.y = 0.006;
        grid.material.transparent = true;
        grid.material.opacity = 0.23;
        modelGroup.add(grid);
        soilParts.push(grid);

        const edges = new THREE.LineSegments(
            new THREE.EdgesGeometry(new THREE.BoxGeometry(4.4, 0.68, 3.0)),
            new THREE.LineBasicMaterial({ color: 0x7f725b, transparent: true, opacity: 0.4 })
        );
        edges.position.y = -0.35;
        modelGroup.add(edges);
        soilParts.push(edges);
        soilParts.forEach((part) => { part.visible = soilVisible; });
    }

    function buildWheat() {
        const stalks = [
            { x: 0, z: 0, h: 2.85 },
            { x: -0.28, z: -0.12, h: 2.45 },
            { x: 0.28, z: 0.14, h: 2.35 }
        ];
        stalks.forEach((s, index) => {
            cylinder(s.x, s.z, s.h, 0.047, "stem");
            leaf(s.x, s.h * 0.30, s.z, 0.78, index % 2 ? -0.62 : 0.62, materials.leaf);
            leaf(s.x, s.h * 0.52, s.z, 0.68, index % 2 ? 0.52 : -0.52, materials.leafLight);
            leaf(s.x, s.h * 0.70, s.z, 0.52, index % 2 ? -0.55 : 0.55, materials.leaf);

            const top = s.h + 0.02;
            const rachis = new THREE.Mesh(new THREE.CylinderGeometry(0.026, 0.035, 0.43, 8), materials.wheat);
            rachis.position.set(s.x, top + 0.20, s.z);
            tag(rachis, "flower");
            for (let row = 0; row < 6; row += 1) {
                const y = top + 0.04 + row * 0.065;
                [-1, 1].forEach((side) => {
                    const grain = ellipsoid(
                        s.x + side * (0.055 + row * 0.002), y, s.z,
                        [0.055, 0.09, 0.045], materials.gold, "flower"
                    );
                    grain.rotation.z = side * -0.25;
                });
            }
        });
    }

    function buildSunflower() {
        cylinder(0, 0, 2.5, 0.095, "stem");
        leaf(0, 0.72, 0, 1.02, 0.62, materials.leaf);
        leaf(0, 1.18, 0, 0.94, -0.58, materials.leafLight);
        leaf(0, 1.60, 0, 0.78, 0.52, materials.leaf);
        leaf(0, 0.98, 0.02, 0.78, 2.55, materials.leafLight);

        const headY = 2.56;
        const disc = new THREE.Mesh(
            new THREE.CylinderGeometry(0.34, 0.34, 0.14, 32), materials.seed
        );
        disc.position.set(0, headY, 0.12);
        disc.rotation.x = Math.PI / 2;
        tag(disc, "flower");
        for (let i = 0; i < 18; i += 1) {
            const angle = i * Math.PI * 2 / 18;
            const petal = ellipsoid(
                Math.cos(angle) * 0.39,
                headY + Math.sin(angle) * 0.39,
                0.12,
                [0.105, 0.23, 0.055], materials.flower, "flower"
            );
            petal.rotation.z = angle - Math.PI / 2;
        }
        for (let i = 0; i < 26; i += 1) {
            const angle = i * 2.399;
            const r = 0.23 * Math.sqrt(i / 26);
            ellipsoid(Math.cos(angle) * r, headY + Math.sin(angle) * r, 0.205,
                [0.025, 0.025, 0.025], materials.gold, "flower");
        }
    }

    function buildSoy() {
        const stems = [
            { x: 0, z: 0, h: 2.15 },
            { x: -0.28, z: 0.02, h: 1.82 },
            { x: 0.30, z: -0.04, h: 1.90 }
        ];
        stems.forEach((s, index) => {
            cylinder(s.x, s.z, s.h, 0.055, "stem");
            tube([[s.x, 0.85, s.z], [s.x + (index - 1) * 0.18, 1.42, s.z], [s.x + (index - 1) * 0.32, 1.78, s.z]], 0.026, materials.stem, "stem");
            [0.70, 1.08, 1.45].forEach((y, j) => {
                const direction = ((index + j) % 2 === 0) ? 1 : -1;
                leaf(s.x, y, s.z, 0.58, direction * 0.62, j % 2 ? materials.leafLight : materials.leaf);
                leaf(s.x, y + 0.07, s.z + 0.02, 0.48, direction * -0.70, materials.leaf);
            });
            for (let j = 0; j < 4; j += 1) {
                const y = 0.78 + j * 0.22;
                const pod = ellipsoid(s.x + (j % 2 ? 0.13 : -0.13), y, s.z + 0.08,
                    [0.18, 0.065, 0.055], materials.leafLight, "flower");
                pod.rotation.z = j % 2 ? 0.22 : -0.22;
            }
        });
    }

    function buildRapeseed() {
        cylinder(0, 0, 2.28, 0.06, "stem");
        const branches = [
            [[0, 1.2, 0], [-0.34, 1.7, 0.03], [-0.46, 2.05, 0.02]],
            [[0, 1.35, 0], [0.34, 1.75, -0.02], [0.42, 2.10, -0.02]],
            [[0, 1.55, 0], [0.02, 1.95, 0.04], [0.05, 2.30, 0.02]]
        ];
        branches.forEach((path, index) => {
            tube(path, 0.028, materials.stem, "stem");
            leaf(path[0][0], path[0][1] - 0.2, path[0][2], 0.82, index === 1 ? -0.7 : 0.7, materials.leaf);
            leaf(path[1][0], path[1][1] - 0.25, path[1][2], 0.64, index === 0 ? 0.62 : -0.62, materials.leafLight);
            for (let j = 0; j < 4; j += 1) {
                const t = j / 4;
                const x = path[1][0] * (1 - t) + path[2][0] * t;
                const y = path[1][1] * (1 - t) + path[2][1] * t;
                ellipsoid(x + 0.04, y, path[1][2], [0.12, 0.045, 0.045], materials.leaf, "flower");
                ellipsoid(x - 0.05, y + 0.12, path[1][2], [0.07, 0.07, 0.07], materials.flower, "flower");
            }
        });
        for (let i = 0; i < 12; i += 1) {
            const angle = i * 2.4;
            const radius = 0.25 + (i % 3) * 0.06;
            ellipsoid(Math.cos(angle) * radius, 2.23 + (i % 4) * 0.07, Math.sin(angle) * radius,
                [0.07, 0.07, 0.07], materials.flower, "flower");
        }
    }

    function clearModel() {
        while (modelGroup.children.length) {
            const object = modelGroup.children[0];
            modelGroup.remove(object);
            object.traverse?.((child) => child.geometry?.dispose?.());
        }
        soilParts = [];
    }

    function showPart(info) {
        partTitle.textContent = info.title;
        partDescription.textContent = info.description;
    }

    function drawCrop(crop) {
        if (!crop) return;
        clearModel();
        addSoil();
        addRoots(crop.code.length);

        if (crop.code === "sunflower") buildSunflower();
        else if (crop.code === "soy") buildSoy();
        else if (crop.code === "rapeseed") buildRapeseed();
        else buildWheat();

        cropName.textContent = crop.name || "Культура";
        const numericPotential = crop.potential === null || crop.potential === undefined
            ? null
            : Number(crop.potential);
        cropPotential.textContent = numericPotential === null || !Number.isFinite(numericPotential)
            ? "—"
            : format.format(numericPotential);

        showPart({
            title: "Модель культуры",
            description: cropDescriptions[crop.code] || "Схематическая модель выбранной культуры. Перетащи объект, чтобы рассмотреть его с разных сторон."
        });
        controls.target.set(0, 1.0, 0);
        camera.position.copy(defaultCamera);
        controls.update();
    }

    function getPartInfo(object) {
        let current = object;
        while (current && current !== scene) {
            if (current.userData?.partInfo) return current.userData.partInfo;
            current = current.parent;
        }
        return null;
    }

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let pointerDown = null;
    renderer.domElement.addEventListener("pointerdown", (event) => {
        pointerDown = { x: event.clientX, y: event.clientY };
    });
    renderer.domElement.addEventListener("pointerup", (event) => {
        if (!pointerDown) return;
        const moved = Math.hypot(event.clientX - pointerDown.x, event.clientY - pointerDown.y);
        pointerDown = null;
        if (moved > 5) return;

        const rect = renderer.domElement.getBoundingClientRect();
        pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
        pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(pointer, camera);
        const hits = raycaster.intersectObjects(modelGroup.children, true);
        let soilInfo = null;
        for (const hit of hits) {
            const info = getPartInfo(hit.object);
            if (!info) continue;
            if (info.title === partInfo.soil.title) {
                soilInfo = info;
                continue;
            }
            showPart(info);
            soilInfo = null;
            break;
        }
        if (soilInfo) showPart(soilInfo);
    });

    resetButton?.addEventListener("click", () => {
        camera.position.copy(defaultCamera);
        controls.target.set(0, 1.0, 0);
        controls.update();
    });

    soilToggleButton?.addEventListener("click", () => {
        soilVisible = !soilVisible;
        soilParts.forEach((part) => { part.visible = soilVisible; });
        soilToggleButton.textContent = soilVisible ? "Скрыть почву" : "Показать почву";
    });

    function resize() {
        const width = Math.max(stage.clientWidth, 280);
        const height = Math.max(stage.clientHeight, 300);
        camera.aspect = width / height;
        camera.updateProjectionMatrix();
        renderer.setSize(width, height);
    }
    if ("ResizeObserver" in window) {
        new ResizeObserver(resize).observe(stage);
    } else {
        window.addEventListener("resize", resize);
    }

    const animate = () => {
        requestAnimationFrame(animate);
        controls.update();
        renderer.render(scene, camera);
    };

    const dataElement = document.getElementById("crop-chart-data");
    let firstCrop = null;
    try {
        const crops = JSON.parse(dataElement?.textContent || "[]");
        firstCrop = crops[0] || null;
    } catch (error) {
        console.warn("Не удалось прочитать данные культур для 3D-модели", error);
    }

    const initialCrop = window.agroCropSelection || firstCrop;
    drawCrop(initialCrop);
    window.addEventListener("agro:crop-selected", (event) => drawCrop(event.detail));
    fallback?.classList.add("is-hidden");
    animate();
}

function showCropModelError(error) {
    console.error("Не удалось запустить 3D-просмотр:", error);
    const fallback = document.getElementById("crop-model-fallback");
    if (fallback) {
        fallback.textContent = "3D-просмотр не загрузился. Проверь подключение к интернету и обнови страницу.";
        fallback.classList.remove("is-hidden");
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => bootCropModel().catch(showCropModelError), { once: true });
} else {
    bootCropModel().catch(showCropModelError);
}
