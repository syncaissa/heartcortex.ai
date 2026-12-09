#!/usr/bin/env python3
"""Builds core/api-index-1.0.json from the OpenAPI file.

The API Index is what lets a HEART Core know the whole API without a large
model. Run it whenever the OpenAPI file changes.
"""
import json, pathlib, re, yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
api = yaml.safe_load((ROOT / "openapi" / "heart-api-1.0.yaml").read_text())

# Words people use for the things the API calls by another name.
PHRASES = {
    "getPulse": ["how are you", "are you ok", "is it working", "health", "status", "alive"],
    "listArrhythmias": ["what is wrong", "any problems", "alarms", "alerts", "faults", "issues"],
    "getRhythm": ["what happened", "recent events", "history", "timeline"],
    "postLifecycleOperation": ["restart", "reboot", "force restart", "hard reboot", "power cycle", "shut down", "power down", "sleep", "wake", "safe mode", "drain", "stop taking new work", "factory reset", "reset the settings", "reset the network", "maintenance mode", "decommission"],
    "getSoftwareUpdates": ["any updates", "check for updates", "available updates", "is there a new version"],
    "postFleetCommandsIdControl": ["pause the rollout", "stop the rollout", "resume the rollout", "cancel the rollout"],
    "patchSubscriptionsId": ["pause notifications", "pause the webhook", "resume notifications"],
    "patchArrhythmia": ["unmute the alarm", "stop silencing", "end the silence", "mute the alarm", "silence the alert", "snooze", "acknowledge", "mark as fixed", "mark resolved", "i have seen it"],
    "getTendingTrialsId": ["show the trial", "did the fix work", "how did the change go"],
    "getMotion": ["where is the robot", "how fast is it going", "robot position"],
    "postMotionGoal": ["go to", "drive to", "move to the dock", "send the robot to"],
    "postMotionHold": ["hold position", "stay where you are", "pause the robot"],
    "postMotionHome": ["go home", "return to base", "go back to the dock"],
    "postMotionJog": ["jog", "nudge the arm", "move a little"],
    "putMotionLimits": ["speed limit", "slow the robot down", "raise the speed limit"],
    "getZones": ["zones", "no-go areas", "geofence"],
    "putZonesId": ["add a no-go zone", "set a speed zone", "change the zone"],
    "deleteZonesId": ["remove the zone", "delete the geofence"],
    "getMaps": ["maps", "localization quality", "is it lost"],
    "putMapsId": ["upload a map", "replace the map"],
    "postMapsIdActivate": ["switch map", "use the new map"],
    "postLocalizationReset": ["relocalize", "reset localization"],
    "getTools": ["tools", "attachments", "what is attached"],
    "postToolsIdOp": ["attach the tool", "detach the forks", "enable the gripper"],
    "getPower": ["power budget", "battery health", "power mode"],
    "putPowerMode": ["eco mode", "save power", "survival mode"],
    "postPowerLoadsIdOp": ["shed the load", "turn off the heater to save power"],
    "postPowerDock": ["go and charge", "dock to charge"],
    "getRedundancy": ["redundancy", "backup units", "which unit is prime"],
    "postRedundancyUnitOp": ["switch to the backup", "isolate the unit"],
    "getRecorder": ["black box", "recorder", "flight recorder"],
    "postRecorderFreeze": ["freeze the recorder", "keep the recording"],
    "getRecorderExport": ["export the black box", "download the recording"],
    "getOperator": ["who is at the controls", "operator"],
    "postOperatorSignIn": ["sign in at the controls", "start my shift"],
    "postOperatorSignOut": ["sign out", "end my shift"],
    "getPermits": ["lockouts", "is it locked out", "permits"],
    "postPermits": ["lock out the machine", "place a lockout", "tag out"],
    "deletePermitsId": ["remove the lockout", "take the lock off"],
    "getEnvironment": ["weather", "wind speed", "environment"],
    "listMissions": ["list missions", "what missions are there", "planned jobs"],
    "postMissions": ["upload a mission", "plan a mission", "send a timeline", "plan the job"],
    "getMission": ["mission status", "how far is the mission", "which step is it on"],
    "simulateMission": ["simulate the mission", "dry run the plan", "try the mission on the twin"],
    "controlMission": ["start the mission", "pause the mission", "abort the mission", "resume the mission", "skip this step"],
    "deleteMission": ["delete the mission", "remove the plan"],
    "getSafety": ["is it stopped", "emergency stop status", "safety state", "is the e-stop pressed"],
    "postSafetyStop": ["stop the robot", "emergency stop", "stop the machine now", "halt the robot"],
    "postSafetyRelease": ["release the stop", "resume after stop", "clear the stop"],
    "executeAction": ["fire the armed action", "execute the armed command", "confirm and run now"],
    "getAuthority": ["who is driving", "who has control", "who controls the robot", "control lease", "is it under remote control"],
    "postAuthorityClaim": ["take control", "drive the robot", "teleoperate", "take over the machine"],
    "postAuthorityRenew": ["renew the control lease", "keep control"],
    "postAuthorityHandover": ["hand over to", "pass control to", "give control to another operator"],
    "postAuthorityRelease": ["release control", "give up control", "let go of the robot"],
    "postAuthorityReclaim": ["take back control at the machine", "reclaim control", "pendant takeover"],
    "getBrain": ["brain status", "is the brain cut", "brain lease", "kill switch", "which models are allowed"],
    "postBrainLift": ["restore the brain", "bring the brain back", "lift the brain cut"],
    "putBrainOffline": ["auto mode", "offline brain", "think without internet", "turn off auto mode"],
    "postTendingStop": ["stop acting", "emergency stop for the ai", "hands off", "stop what you are doing", "do nothing on your own", "stop autonomy", "stop all automatic actions"],
    "getPresenceMethods": ["my passkeys", "how can i approve"],
    "postPresenceMethods": ["add a passkey", "register my phone for approvals"],
    "putTendingAutonomy": ["only suggest", "ask me first", "autonomy", "let it act"],
    "putTendingAllowlistTarget": ["allow this without asking", "let it do this automatically"],
    "deleteTendingAllowlistTarget": ["stop doing this automatically", "always ask before this"],
    "getSoftware": ["firmware version", "what version", "installed software"],
    "postSoftwareUpdates": ["update firmware", "upgrade", "install new version", "patch"],
    "postSoftwareRollback": ["undo the update", "previous firmware", "downgrade"],
    "getSoftwareSbom": ["bill of materials", "sbom", "open source components"],
    "getPlatform": ["battery", "power source", "wifi signal", "network", "clock", "time sync", "hardware model"],
    "getComponents": ["parts", "what is inside", "modules installed", "sensors attached"],
    "getDependencies": ["what does it depend on", "external services"],
    "getProperties": ["readings", "current values", "sensor values"],
    "getConfig": ["settings", "configuration"],
    "patchConfig": ["change setting", "change the configuration", "set the option"],
    "postConfigRollback": ["undo the settings", "restore old settings"],
    "getLogs": ["logs", "log file", "debug output"],
    "getMetrics": ["metrics", "graphs", "trends"],
    "getDiagnostics": ["which tests", "available tests"],
    "postDiagnosticsTest": ["run a self test", "test yourself", "check the hardware", "run diagnostics"],
    "postDiagnosticsBundle": ["support bundle", "send logs to support", "collect debug information"],
    "getAiUsage": ["how much ai cost", "ai spending", "token usage"],
    "putAiPolicy": ["change budget", "use another ai provider", "spending limit"],
    "postDataErase": ["delete my data", "forget me", "erase my information"],
    "postDataExport": ["download my data", "export my data", "copy of my data"],
    "postConsents": ["i agree", "give consent"],
    "getAudit": ["who changed", "who did this", "audit", "access log"],
    "postSecurityRotate": ["rotate keys", "renew certificate", "change the keys"],
    "getSecurity": ["certificate expiry", "secure boot"],
    "postSchedules": ["do this later", "tonight", "every sunday", "schedule", "maintenance window"],
    "getSchedules": ["what is scheduled", "planned jobs"],
    "postArtifacts": ["upload a file"],
    "getArtifacts": ["stored files", "recordings", "reports available"],
    "getEvolution": ["which model", "what ai model"],
    "postFeedback": ["that was wrong", "good answer", "bad answer"],
    "postArrhythmias": ["i want to report", "report a problem", "something is broken"],
    "getCapabilities": ["what can you do", "help", "commands", "abilities"],
    "postFleetCommands": ["all devices", "every unit", "whole fleet", "all systems at the site"],
    "getPeers": ["who do you trust", "connected systems"],
    "getAccessGrants": ["who has access", "who can use it"],
    "putAccessGrantsPrincipal": ["give access", "share with the installer"],
    "deleteAccessGrantsPrincipal": ["remove access", "revoke access"],
    "postProvisioningRelease": ["give up ownership", "release the device", "i sold it"],
    "discoverCard": ["who are you", "identify yourself"],
    "getFleetArrhythmias": ["alerts on all devices", "problems across the fleet", "which systems have alarms", "every open alert"],
    "getFleetHealth": ["fleet health", "how are all the devices", "which systems are down", "status of every unit"],
    "postProvisioningClaimStart": ["claim this device", "take ownership", "set up as owner", "claim code"],
    "postMutes": ["mute alerts", "quiet while i work", "do not page anyone", "mute notifications", "stop the alarms during the test"],
    "getMutes": ["what is muted", "active mutes"],
    "deleteMutesId": ["unmute", "end the mute", "notify again"],
    "getSoftwarePolicy": ["update policy", "update channel", "when does it update"],
    "putSoftwarePolicy": ["turn on automatic updates", "turn off automatic updates", "update window", "switch to the beta channel", "auto update"],
    "getMonitoring": ["which hub", "where does it report", "monitor site"],
    "putMonitoring": ["move to another hub", "change the monitor site", "report to my own hub"],
    "putBrainCommandCenter": ["change the command center", "move to another command center"],
    "postComponentsIdService": ["record a calibration", "i calibrated it", "replaced the part", "log a repair", "service record"],
    "listReceipts": ["what data left", "what was sent to the cloud"],
    "getAgents": ["which agents are running", "list agents", "running agents"],
    "postAgentsIdStop": ["stop the agent", "kill the agent", "end the agent and its children"],
    "getAgentsDefinitions": ["agent definitions", "what agents can it run"],
    "getMotionEnvelopes": ["motion envelope", "how fast may the policy move", "workspace limits"],
    "getEvolutionAibomModelDigest": ["ai bill of materials", "aibom", "what is in the model"],
    "getEvolutionDrift": ["model drift", "is the model drifting"],
    "postEvolutionRestore": ["restore the factory model", "back to factory ai", "undo what it learned"],
    "getEvolutionLearning": ["is it learning", "learning settings", "what may it learn"],
    "putEvolutionLearning": ["turn off learning", "stop learning", "turn on learning"],
}


def build():
    ops = []
    for path, item in api["paths"].items():
        for method, op in item.items():
            if method not in ("get", "post", "put", "patch", "delete"):
                continue
            params = re.findall(r"{(\w+)}", path)
            scopes = [s for r in op.get("security", []) for s in r.get("oauth2", [])]
            entry = {"id": op["operationId"], "method": method.upper(), "path": path,
                     "featureSet": op["x-heart-feature-set"], "summary": op["summary"],
                     "risk": op.get("x-heart-risk", "read" if method == "get" else "none"),
                     "phrases": PHRASES.get(op["operationId"], [])}
            if params:
                entry["params"] = params
            if scopes:
                entry["scope"] = scopes[0]
            ops.append(entry)
    return {"version": "1.0", "operations": ops}


if __name__ == "__main__":
    index = build()
    known = {o["id"] for o in index["operations"]}
    unknown = set(PHRASES) - known
    assert not unknown, f"phrases for unknown operations: {unknown}"
    out = ROOT / "core" / "api-index-1.0.json"
    out.write_text(json.dumps(index, separators=(",", ":"), ensure_ascii=False) + "\n")
    print(f"{len(known)} operations, {out.stat().st_size} bytes")
