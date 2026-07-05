document.addEventListener("DOMContentLoaded", () => {
    // 1. Page Transition Fade In on Load
    const overlay = document.querySelector(".transition-overlay");
    if (overlay) {
        // Wait a small bit to ensure DOM elements render, then fade out the overlay
        setTimeout(() => {
            overlay.classList.add("fade-out");
        }, 50);
    }

    // Intercept menu link clicks for Page Transition Fade Out
    document.querySelectorAll("a").forEach(link => {
        // Ignore external, hash links, copy actions, or new tab links
        if (
            link.hostname === window.location.hostname &&
            !link.getAttribute("target") &&
            !link.href.includes("logout") &&
            !link.href.includes("#") &&
            !link.href.startsWith("javascript:")
        ) {
            link.addEventListener("click", (e) => {
                // If ctrl or cmd key is pressed, open in new tab normally
                if (e.metaKey || e.ctrlKey) return;
                
                e.preventDefault();
                const targetUrl = link.href;
                
                if (overlay) {
                    overlay.classList.remove("fade-out");
                    setTimeout(() => {
                        window.location.href = targetUrl;
                    }, 350); // Matches transition time
                } else {
                    window.location.href = targetUrl;
                }
            });
        }
    });

    // 2. Stagger Entrance Animations with IntersectionObserver
    const animateElements = document.querySelectorAll(".stagger-item, .animate-on-scroll");
    if ('IntersectionObserver' in window) {
        const observerOptions = {
            threshold: 0.1,
            rootMargin: "0px 0px -50px 0px"
        };
        
        const observer = new IntersectionObserver((entries, observer) => {
            let delay = 0;
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    const target = entry.target;
                    // Stagger sibling elements that intersect together
                    setTimeout(() => {
                        target.classList.add("visible");
                        
                        // If it's a progress bar fill, set the width from custom data-width attribute
                        const progressBar = target.querySelector(".progress-bar-fill");
                        if (progressBar) {
                            progressBar.style.width = progressBar.getAttribute("data-width") + "%";
                        }
                    }, delay);
                    
                    delay += 80; // 80ms stagger delay
                    observer.unobserve(target);
                }
            });
        }, observerOptions);

        animateElements.forEach(el => observer.observe(el));
    } else {
        // Fallback for older browsers
        animateElements.forEach(el => {
            el.classList.add("visible");
            const progressBar = el.querySelector(".progress-bar-fill");
            if (progressBar) {
                progressBar.style.width = progressBar.getAttribute("data-width") + "%";
            }
        });
    }

    // 3. Count Up Animation for Stats
    const countUpElements = document.querySelectorAll(".count-up");
    countUpElements.forEach(el => {
        const targetValue = parseInt(el.getAttribute("data-target"), 10) || 0;
        const duration = 1200; // ms
        const startTime = performance.now();
        
        const updateCount = (now) => {
            const progress = Math.min((now - startTime) / duration, 1);
            // Ease out function
            const easeProgress = 1 - Math.pow(1 - progress, 3);
            const currentValue = Math.floor(easeProgress * targetValue);
            
            el.textContent = currentValue.toLocaleString('id-ID');
            
            if (progress < 1) {
                requestAnimationFrame(updateCount);
            } else {
                el.textContent = targetValue.toLocaleString('id-ID');
            }
        };
        
        requestAnimationFrame(updateCount);
    });

    // 4. Toast dismiss logic & Auto dismiss after 4 seconds
    const toasts = document.querySelectorAll(".glass-toast");
    toasts.forEach(toast => {
        const closeBtn = toast.querySelector(".toast-close");
        if (closeBtn) {
            closeBtn.addEventListener("click", () => {
                dismissToast(toast);
            });
        }
        
        // Auto-dismiss after 4 seconds
        setTimeout(() => {
            dismissToast(toast);
        }, 4000);
    });

    function dismissToast(toast) {
        toast.style.opacity = "0";
        toast.style.transform = "translateY(-20px) scale(0.9)";
        setTimeout(() => {
            toast.remove();
        }, 300);
    }

    // 5. Mobile Hamburg Menu Toggle
    const hamburgerBtn = document.getElementById("hamburgerBtn");
    const sidebar = document.querySelector(".sidebar");
    const sidebarOverlay = document.querySelector(".sidebar-overlay");
    const closeSidebarBtn = document.getElementById("closeSidebarBtn");

    if (hamburgerBtn && sidebar && sidebarOverlay) {
        const toggleSidebar = () => {
            sidebar.classList.toggle("active");
            sidebarOverlay.classList.toggle("active");
        };

        hamburgerBtn.addEventListener("click", toggleSidebar);
        sidebarOverlay.addEventListener("click", toggleSidebar);
        if (closeSidebarBtn) {
            closeSidebarBtn.addEventListener("click", toggleSidebar);
        }
    }
});

// 6. Global Copy to Clipboard function with toast feedback
window.copyToClipboard = function(text, buttonElement) {
    if (!text) return;
    
    navigator.clipboard.writeText(text).then(() => {
        // Find or create toast container
        let toastContainer = document.querySelector(".toast-container");
        if (!toastContainer) {
            toastContainer = document.createElement("div");
            toastContainer.className = "toast-container";
            document.body.appendChild(toastContainer);
        }
        
        // Create success toast
        const toast = document.createElement("div");
        toast.className = "glass-toast toast-success";
        toast.innerHTML = `
            <div class="toast-content">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="color:var(--success)"><polyline points="20 6 9 17 4 12"></polyline></svg>
                <span>Teks berhasil disalin!</span>
            </div>
            <button class="toast-close">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
            </button>
        `;
        
        toastContainer.appendChild(toast);
        
        // Setup manual close on toast
        toast.querySelector(".toast-close").addEventListener("click", () => {
            toast.style.opacity = "0";
            toast.style.transform = "translateY(-20px) scale(0.9)";
            setTimeout(() => toast.remove(), 300);
        });
        
        // Auto-remove toast in 3 seconds
        setTimeout(() => {
            toast.style.opacity = "0";
            toast.style.transform = "translateY(-20px) scale(0.9)";
            setTimeout(() => toast.remove(), 300);
        }, 3000);
        
        // Visual button feedback if provided
        if (buttonElement) {
            const originalHTML = buttonElement.innerHTML;
            buttonElement.innerHTML = `
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"></polyline></svg>
                <span>Copied!</span>
            `;
            buttonElement.style.color = "var(--success)";
            buttonElement.style.borderColor = "var(--success)";
            
            setTimeout(() => {
                buttonElement.innerHTML = originalHTML;
                buttonElement.style.color = "";
                buttonElement.style.borderColor = "";
            }, 2000);
        }
    }).catch(err => {
        console.error("Gagal menyalin teks: ", err);
    });
};
