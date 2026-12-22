frappe.ui.form.on("Drift Snapshot", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Download for Another Site"), () => {
			const content = JSON.stringify({ site: frm.doc.source_site, state: JSON.parse(frm.doc.data) });
			const link = document.createElement("a");
			link.href = URL.createObjectURL(new Blob([content], { type: "application/json" }));
			link.download = `${frm.doc.name}.json`;
			link.click();
			URL.revokeObjectURL(link.href);
		});
	},
});
