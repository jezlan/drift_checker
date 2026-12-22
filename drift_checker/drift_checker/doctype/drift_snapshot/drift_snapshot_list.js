frappe.listview_settings["Drift Snapshot"] = {
	onload(listview) {
		// Frappe clears the main button on lists whose records cannot be created by hand,
		// so replace the method it calls each time it redraws that button
		listview.set_primary_action = () =>
			listview.page.set_primary_action(__("Take Snapshot"), () =>
				frappe.prompt(
					[
						{ fieldname: "title", fieldtype: "Data", label: __("Title"), reqd: 1 },
						{ fieldname: "is_baseline", fieldtype: "Check", label: __("Use as the baseline") },
					],
					(values) =>
						frappe
							.xcall("drift_checker.api.take_snapshot", values)
							.then((name) => frappe.set_route("Form", "Drift Snapshot", name)),
					__("Take Snapshot")
				)
			);
		listview.set_primary_action();
		listview.page.add_inner_button(__("Import From Another Site"), () => {
			const input = document.createElement("input");
			input.type = "file";
			input.accept = ".json";
			input.onchange = async () => {
				const content = await input.files[0].text();
				const name = await frappe.xcall("drift_checker.api.import_snapshot", { content });
				frappe.set_route("Form", "Drift Snapshot", name);
			};
			input.click();
		});
	},
};
