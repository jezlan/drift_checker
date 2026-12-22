frappe.listview_settings["Drift Report"] = {
	get_indicator(doc) {
		return doc.status === "Clean"
			? [__("Clean"), "green", "status,=,Clean"]
			: [__("Drift Found"), "red", "status,=,Drift Found"];
	},
	onload(listview) {
		// Frappe clears the main button on lists whose records cannot be created by hand,
		// so replace the method it calls each time it redraws that button
		listview.set_primary_action = () =>
			listview.page.set_primary_action(__("Run Check"), () => {
				const dialog = new frappe.ui.Dialog({
					title: __("Check this site for drift"),
					fields: [
						{
							fieldname: "compare_with",
							fieldtype: "Select",
							label: __("Compare With"),
							options: ["Baseline", "App Files (Git)", "Snapshot"],
							default: "Baseline",
							reqd: 1,
						},
						{
							fieldname: "snapshot",
							fieldtype: "Link",
							label: __("Snapshot"),
							options: "Drift Snapshot",
							depends_on: "eval:doc.compare_with === 'Snapshot'",
							mandatory_depends_on: "eval:doc.compare_with === 'Snapshot'",
							description: __("Can be a snapshot imported from another site."),
						},
					],
					primary_action_label: __("Run Check"),
					primary_action(values) {
						dialog.hide();
						frappe
							.xcall("drift_checker.api.run_check", values)
							.then((name) => frappe.set_route("Form", "Drift Report", name));
					},
				});
				dialog.show();
			});
		listview.set_primary_action();
		listview.page.add_inner_button(__("Snapshots"), () => frappe.set_route("List", "Drift Snapshot"));
		listview.page.add_inner_button(__("Settings"), () => frappe.set_route("Form", "Drift Checker Settings"));
	},
};
