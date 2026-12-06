(* A tool check, not a result: a toy switch, to show that Isabelle/HOL runs here. *)
theory ToolCheck
  imports Main
begin

record state = cuts :: "nat set" lease :: bool

definition renew :: "state \<Rightarrow> state" where "renew s = s\<lparr>lease := True\<rparr>"
definition runs :: "state \<Rightarrow> bool" where "runs s \<longleftrightarrow> lease s \<and> cuts s = {}"

text \<open>A lease never removes a cut.\<close>
lemma lease_keeps_cuts: "c \<in> cuts s \<Longrightarrow> c \<in> cuts (renew s)"
  by (simp add: renew_def)

lemma cut_stops: "\<not> runs (renew (s\<lparr>cuts := insert c (cuts s)\<rparr>))"
  by (simp add: runs_def renew_def)

end
