/*==================== SHOW NAVBAR ====================*/
const showMenu = (headerToggle, navbarId) => {
    const toggleBtn = document.getElementById(headerToggle),
        nav__menu = document.getElementById(navbarId);

    // Validate that variables exist
    if (toggleBtn && nav__menu) {
        toggleBtn.addEventListener('click', () => {
            // We add the show-menu class to the div tag with the nav__menu class
            nav__menu.classList.toggle('show-menu');
            // Change icon and rotate it
            toggleBtn.classList.toggle('bx-x');
            toggleBtn.querySelector('.nav__dropdown-icon').style.transform =
                nav__menu.classList.contains('show-menu') ? 'rotate(180deg)' : 'rotate(0deg)';
        });
    }
};

// dropdown click wise show
document.addEventListener("DOMContentLoaded", function () {
    // Your showMenu function
    showMenu('header-toggle', 'navbar');

    var dropdowns = document.querySelectorAll(".nav__dropdown");

    dropdowns.forEach(function (dropdown) {
        dropdown.addEventListener("click", function (event) {
            // Toggle the class "active" to show/hide the dropdown content
            this.classList.toggle("active");

            // Rotate the dropdown-icon
            this.querySelector('.nav__dropdown-icon').style.transform =
                this.classList.contains("active") ? 'rotate(180deg)' : 'rotate(0deg)';

            // Store the state in localStorage
            var state = this.classList.contains("active") ? "active" : "inactive";
            localStorage.setItem(this.id + "-state", state);

            // Prevent closing other dropdowns when one is clicked
            event.stopPropagation();
        });
    });
});

/*==================== LINK ACTIVE ====================*/
document.addEventListener("DOMContentLoaded", function () {
    const menuLinks = document.querySelectorAll(".nav__link");
    const menuLinkMenus = document.querySelectorAll(".nav__link__menu");

    window.setActiveLink = function () {
        const currentPath = window.location.pathname;
        menuLinks.forEach(link => {
            const parentDropdown = link.closest('.nav__dropdown');
            if (parentDropdown) {
                const parentMenu = parentDropdown.querySelector('.nav__link__menu');
                if (link.getAttribute("href") === currentPath) {
                    link.classList.add("active");
                    if (parentMenu) {
                        parentMenu.classList.add("active");
                    }
                } else {
                    link.classList.remove("active");
                }
            }
        });

        // Update nav__link__menu active state
        menuLinkMenus.forEach(menu => {
            const hasActiveLink = menu.nextElementSibling.querySelector('.nav__link.active') !== null;
            if (!hasActiveLink) {
                menu.classList.remove("active");
            }
        });
    }

    // Initial call to set the active link based on the current URL
    setActiveLink();

    // Event listener for clicks on menu links
    menuLinks.forEach(link => {
        link.addEventListener("click", function () {
            // Remove active class from all links
            menuLinks.forEach(link => link.classList.remove("active"));
            menuLinkMenus.forEach(menu => menu.classList.remove("active"));

            // Add active class to the clicked link
            link.classList.add("active");
            const parentDropdown = link.closest('.nav__dropdown');
            if (parentDropdown) {
                const parentMenu = parentDropdown.querySelector('.nav__link__menu');
                if (parentMenu) {
                    parentMenu.classList.add("active");
                }
            }

            // Store the active link's href in localStorage
            localStorage.setItem("activeLink", link.getAttribute("href"));
        });
    });

    // Check and set the active link based on localStorage on page load
    const activeLink = localStorage.getItem("aactiveLink");
    if (activeLink && activeLink !== window.location.pathname) {
        // Update the URL without reloading the page
        window.history.pushState(null, null, activeLink);
    }

    // Set the active link based on the current URL or localStorage
    setActiveLink();

    // Listen for URL changes and set the active link accordingly
    window.addEventListener("popstate", setActiveLink);

    // Listen for manual URL changes (such as typing in the URL bar)
    window.addEventListener("load", setActiveLink);
});

function navigateTo(url) {
    localStorage.setItem("activeLink", url);
    window.history.pushState(null, null, url);
    setActiveLink(); // Update active link before changing location
    location.href = url; // Trigger page load after setting active link
}

/*==================== LINK ACTIVE END ====================*/


// Date picker
$(document).ready(function () {
    $(".datepicker").datepicker({
        dateFormat: 'yy-mm-dd',
        changeYear: true,
        changeMonth: true
    });
});


// circle loader  (now shows the TBOX branded loader when the page has it)
function circleloaderstart() {
    if (window.TBLoader) { window.TBLoader.show(); return; }
    document.getElementById('circleloader').style.display = 'grid';
}

function circleloaderstop() {
    setTimeout(function () {
        if (window.TBLoader) { window.TBLoader.hide(); return; }
        document.getElementById('circleloader').style.display = 'none';
    }, 1100);
}

// line loader  (now shows the TBOX branded loader when the page has it)
function lineloaderstart() {
    if (window.TBLoader) { window.TBLoader.show(); return; }
    document.getElementById('line_loader').style.display = 'flex';
}

function lineloaderstop() {
    setTimeout(function () {
        if (window.TBLoader) { window.TBLoader.hide(); return; }
        document.getElementById('line_loader').style.display = 'none';
    }, 1100);
}

// tab panel click: no loader any more. The tab contents are already on the page, so switching is instant;
// the old loader here held the screen for 2-5 seconds on every tab click. A tab that fetches data shows the
// small top chip from tbox_loader.html by itself, and a real page change still shows the full loader.

//tab content show hide #example: type,uom,category,supplier,manufecturer etc setup tab  
document.addEventListener("DOMContentLoaded", function () {
    // Attach a click event listener to each tab link
    var tabLinks = document.querySelectorAll('.nav-link');

    tabLinks.forEach(function (tabLink) {
        tabLink.addEventListener('click', function (event) {
            // Prevent the default behavior of the anchor tag
            event.preventDefault();

            // Get the target tab and its content
            var tabId = this.getAttribute('href').substring(1);
            var tabContent = document.getElementById(tabId);

            // Hide all tabs and their contents
            hideAllTabs();

            // Show the clicked tab and its content
            this.classList.add('active');
            tabContent.classList.add('show', 'active');

            // Store the active tab in localStorage
            localStorage.setItem('activeTab', tabId);
        });
    });

    // Load the active tab from localStorage on page load
    var activeTabId = localStorage.getItem('activeTab');
    if (activeTabId) {
        var activeTabLink = document.querySelector(`.nav-link[href="#${activeTabId}"]`);
        if (activeTabLink) {
            activeTabLink.click();
        }
    }
});

function hideAllTabs() {
    // Hide all tabs and their contents
    var allTabs = document.querySelectorAll('.nav-link');
    var allContents = document.querySelectorAll('.tab-pane');

    allTabs.forEach(function (tab) {
        tab.classList.remove('active');
    });

    allContents.forEach(function (content) {
        content.classList.remove('show', 'active');
    });
}



// notification toast variables
const notificationToast = document.querySelector('[data-toast]');
const toastCloseBtn = document.querySelector('[data-toast-close]');

// notification toast eventListener
if (toastCloseBtn) {
    toastCloseBtn.addEventListener('click', function () {
        notificationToast.classList.add('closed');  // Hide the toast when close button is clicked

        // Show the toast again after 10 seconds (adjust as needed)
        setTimeout(() => {
            notificationToast.classList.remove('closed');  // Remove 'closed' class to show the toast again
        }, 1000); // Show the toast again after 10 seconds
    });
}

//////////////////////////////// jarvis assistant command scrpt start ////////////////////////////////
document.addEventListener("DOMContentLoaded", function () {

    const SpeechRecognitionAPI = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognitionAPI) {
        console.error("❌ This browser does not support SpeechRecognition. Use Chrome or Edge.");
        return;
    }

    const recognition = new SpeechRecognitionAPI();
    recognition.lang = 'en-US';
    recognition.continuous = true;
    recognition.interimResults = false;

    let isActivated = false;
    let pendingField = null;
    let voiceCommands = [];
    let isListening = false;
    let isSpeaking = false;
    let ttsQueue = [];
    let selectedVoice = null;

    // ✅ FIX #3: prefer a LOCAL voice (localService: true) — avoids Edge's known bug
    // with remote/network voices, and avoids the network round-trip entirely.
    function loadVoices() {
        const voices = speechSynthesis.getVoices();

        if (!voices.length) return;

        // Prefer Google voices because Microsoft David is failing
        selectedVoice =
            voices.find(v => v.name === "Google US English") ||
            voices.find(v => v.name.includes("Google")) ||
            voices.find(v => v.name.includes("Zira")) ||
            voices.find(v => v.name.includes("David")) ||
            voices.find(v => v.lang === "en-US") ||
            voices[0];

        console.log("Selected:", selectedVoice.name);
    }
    loadVoices();
    speechSynthesis.onvoiceschanged = loadVoices;

    fetch('/static/jarvis_assistant/voice_commands.json')
        .then(res => {
            if (!res.ok) throw new Error(`HTTP ${res.status}: ${res.statusText}`);
            return res.json();
        })
        .then(data => {
            voiceCommands = data;
            console.log(`✅ Loaded ${voiceCommands.length} voice commands`);
        })
        .catch(err => console.error("❌ Failed to load voice_commands.json:", err));

    function startRecognition() {
        if (isListening || isSpeaking) return;
        try {
            recognition.start();
            isListening = true;
            console.log("🎤 Recognition started");
        } catch (e) {
            console.warn("⚠️ Recognition start failed:", e.message);
        }
    }

    // ✅ FIX #9: click now ONLY speaks. Recognition is started from utterance.onend,
    // so TTS and Recognition never try to claim the audio device at the same time.
    const micIcon = document.getElementById("voice_assistant");
    if (micIcon) {
        micIcon.addEventListener("click", function () {
            console.log("🎤 Mic icon clicked");
            safeSpeak("Voice assistant reactivated. Say Jarvis.");
        });
    } else {
        console.error("❌ #voice_assistant element not found in DOM. Check your HTML id.");
    }

    recognition.onresult = function (event) {
        const command = event.results[event.results.length - 1][0].transcript.toLowerCase().trim();
        console.log("🎙 Command heard:", command);

        if (!isActivated && command.includes("jarvis")) {
            isActivated = true;
            safeSpeak("Yes, how can I help you?");
            return;
        }

        if (isActivated) {
            isActivated = false;

            const match = findBestMatch(command, voiceCommands);
            if (match) {
                console.log("✅ Matched command:", match.command_name, "→", match.feature_page_link);
                safeSpeak("Redirecting to " + match.command_name);
                setTimeout(() => {
                    window.location.href = match.feature_page_link;
                }, 900);
                return;
            }

            const fieldFilled = tryFillForm(command);
            if (fieldFilled) return;

            console.warn("⚠️ No match found for:", command, "| voiceCommands length:", voiceCommands.length);
            safeSpeak("Sorry, I didn't understand that.");
        }
    };

    recognition.onerror = function (event) {
        isListening = false;

        if (event.error === "aborted" || event.error === "no-speech") {
            console.log(`ℹ️ Recognition stopped (${event.error}) — ignoring, not a real error.`);
            return;
        }

        console.error("🎤 Recognition error:", event.error);

        if (event.error === "not-allowed" || event.error === "service-not-allowed") {
            console.error("❌ Microphone permission denied. Check browser site settings.");
            return;
        }

        safeSpeak("Microphone error occurred.");
    };

    // ✅ FIX #5: recognition no longer auto-restarts itself here at all —
    // that job now belongs entirely to utterance.onend, so there's only ONE
    // place in the whole app that decides "ok, mic can turn back on now."
    recognition.onend = function () {
        isListening = false;
        console.log("🔁 Recognition ended (mic released).");
    };

    function safeSpeak(text) {
        console.log("🔊 Queued to speak:", text);
        ttsQueue.push(text);

        if (isListening) {
            try { recognition.stop(); } catch (e) { }
            // wait for onend, then flush (give the mic time to actually release)
            const waitForMicRelease = setInterval(() => {
                if (!isListening) {
                    clearInterval(waitForMicRelease);
                    setTimeout(flushSpeechQueue, 300); // ✅ FIX #5: 300-500ms buffer
                }
            }, 50);
        } else {
            flushSpeechQueue();
        }
    }

    // ✅ FIX #1: cancel() then wait, don't cancel()+speak() in the same tick
    // ✅ FIX #2: retry properly resets isSpeaking BEFORE recursing
    // ✅ FIX #4: explicit rate/pitch/volume to dodge Windows voice default bugs
    function flushSpeechQueue(retryCount = 0) {
        if (isSpeaking || ttsQueue.length === 0) return;

        const text = ttsQueue[0];
        isSpeaking = true;

        const doSpeak = () => {
            const utterance = new SpeechSynthesisUtterance(text);
            utterance.lang = 'en-US';
            utterance.rate = 1;
            utterance.pitch = 1;
            utterance.volume = 1;
            if (selectedVoice) utterance.voice = selectedVoice;

            console.log("🔍 Debug:", {
                speaking: speechSynthesis.speaking,
                pending: speechSynthesis.pending,
                paused: speechSynthesis.paused,
                voice: utterance.voice?.name,
                localService: utterance.voice?.localService,
                lang: utterance.lang
            });

            utterance.onstart = () => console.log("🔊 Speech started:", text);

            utterance.onerror = (e) => {
                console.error(`❌ Speech synthesis error (attempt ${retryCount + 1}):`, e.error);

                // ✅ FIX #2: cancel + reset state BEFORE retrying, with a real delay
                speechSynthesis.cancel();
                setTimeout(() => {
                    isSpeaking = false;
                    if (e.error === "synthesis-failed" && retryCount < 2) {
                        console.log("🔁 Retrying speech after synthesis-failed...");
                        flushSpeechQueue(retryCount + 1);
                    } else {
                        ttsQueue.shift(); // give up on this line
                        if (ttsQueue.length > 0) {
                            flushSpeechQueue();
                        } else {
                            startRecognition(); // ✅ FIX #9: recognition resumes only from here
                        }
                    }
                }, 300);
            };

            utterance.onend = () => {
                console.log("🔊 Finished speaking:", text);
                isSpeaking = false;
                ttsQueue.shift();
                if (ttsQueue.length > 0) {
                    flushSpeechQueue();
                } else {
                    startRecognition(); // ✅ FIX #9: TTS finished → NOW start listening
                }
            };

            speechSynthesis.speak(utterance);
        };

        // ✅ FIX #1: never cancel()+speak() in the same tick
        if (speechSynthesis.speaking || speechSynthesis.pending) {
            speechSynthesis.cancel();
            setTimeout(doSpeak, 150);
        } else {
            doSpeak();
        }
    }

    function speak(text) {
        safeSpeak(text);
    }

    function tryFillForm(command) {
        const fields = document.querySelectorAll("input, textarea, select");

        if (pendingField) {
            const value = command.replace(/\s+/g, '');
            pendingField.value = value;
            console.log(`✅ Voice value "${value}" set to field "${pendingField.name || pendingField.id}"`);
            speak(`Value set to ${value}`);
            pendingField = null;
            return true;
        }

        if (command.startsWith("click")) {
            const fieldNameFromVoice = command.replace("click", "").toLowerCase().trim();

            for (let field of fields) {
                const label = document.querySelector(`label[for='${field.id}']`);
                const keyText = (label?.innerText || field.placeholder || field.name || '').toLowerCase().trim();

                if (keyText && keyText.includes(fieldNameFromVoice)) {
                    field.focus();
                    pendingField = field;
                    console.log(`🖱️ Focused on field: "${keyText}"`);
                    speak("Say the value now.");
                    return true;
                }
            }

            console.warn(`⚠️ No match found for field: ${fieldNameFromVoice}`);
            speak(`Sorry, I couldn't find ${fieldNameFromVoice}`);
            return true;
        }

        if (command.includes("submit")) {
            const form = document.querySelector("form");
            if (form) {
                form.submit();
                console.log("✅ Form submitted");
                speak("Form submitted");
                return true;
            }
        }

        return false;
    }

    function similarity(str1, str2) {
        let longer = str1, shorter = str2;
        if (str1.length < str2.length) [longer, shorter] = [shorter, longer];
        const longerLength = longer.length;
        if (longerLength === 0) return 1.0;
        return (longerLength - editDistance(longer, shorter)) / parseFloat(longerLength);
    }

    function editDistance(s1, s2) {
        s1 = s1.toLowerCase(); s2 = s2.toLowerCase();
        const costs = [];
        for (let i = 0; i <= s1.length; i++) {
            let lastValue = i;
            for (let j = 0; j <= s2.length; j++) {
                if (i === 0) costs[j] = j;
                else if (j > 0) {
                    let newValue = costs[j - 1];
                    if (s1.charAt(i - 1) !== s2.charAt(j - 1)) {
                        newValue = Math.min(Math.min(newValue, lastValue), costs[j]) + 1;
                    }
                    costs[j - 1] = lastValue;
                    lastValue = newValue;
                }
            }
            if (i > 0) costs[s2.length] = lastValue;
        }
        return costs[s2.length];
    }

    function findBestMatch(inputCommand, commandList) {
        for (const item of commandList) {
            if (inputCommand.includes(item.command_name.toLowerCase())) {
                return item;
            }
        }

        let bestMatch = null;
        let bestScore = 0;
        for (const item of commandList) {
            const score = similarity(inputCommand, item.command_name.toLowerCase());
            console.log(`   ↳ comparing "${inputCommand}" vs "${item.command_name}" = ${score.toFixed(2)}`);
            if (score > 0.6 && score > bestScore) {
                bestScore = score;
                bestMatch = item;
            }
        }
        return bestMatch;
    }
});


//////////////////////////////// jarvis assistant command scrpt end ////////////////////////////////

//////////////////////////////// not use its always on in microphone ////////////////////////////////
//not use its always on in microphone
// recognition.onerror = function (event) {
//         console.error("🎤 Speech recognition error:", event.error);
//         speak("Microphone error occurred.");
//     };

//     recognition.onend = function () {
//         console.warn("🎤 Voice recognition ended. Restarting...");
//         recognition.start();
//     };