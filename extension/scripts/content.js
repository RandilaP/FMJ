// This code runs inside the webpage, so it can read the page's HTML.
// The popup cannot read the webpage directly; it asks this script for the links.
chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    // Ignore messages that are intended for a different feature.
    if (message.type !== 'extractLinks') {
        return;
    }

    // querySelectorAll finds every anchor (<a>) that has an href attribute.
    // Array.from converts the result into a normal JavaScript array.
    const links = Array.from(document.querySelectorAll('a[href]'))
        .filter(link => {
            // includes() checks whether this text appears anywhere in the URL.
            // This allows paths, query parameters, and fragments after the domain.
            //remove google.com links and any other links that are not greenhouse job links
            return (
                link.href.includes('job-boards.greenhouse.io')
                || link.href.includes('boards.greenhouse.io')
            ) && !link.href.includes('google.com');
        })
        .map(link => ({
            // textContent is the text the user sees inside the link.
            // Use the URL when the link has no visible text.
            href: link.href,
            text: link.textContent.trim() || link.href
        }));

    // Send the filtered links back to the popup.
    sendResponse({ links });
});