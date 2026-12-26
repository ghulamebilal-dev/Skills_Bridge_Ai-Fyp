/** Phase 03 student-journey API contract (backend /phase03 implements this). */

export interface Onboarding {
  academic_level: string | null; institution: string | null;
  degree_program: string | null; current_semester: string | null;
  previous_background: string | null; relevant_experience: string | null;
  technical_skills: Record<string, string>;
  programming_languages: string[]; learning_interests: string[];
  current_step: number; status: string; percent: number;
  completed_at: string | null;
  options: { academic_levels: string[]; technical_skills: string[];
             skill_levels: string[]; interests: string[] };
}

export interface Preferences {
  goals: string[]; custom_goal: string | null; budget: string | null;
  learning_mode: string | null; available_days: string[];
  preferred_start: string | null; preferred_end: string | null;
  daily_minutes: number | null; weekly_hours: number | null;
  research_mode: boolean | null; research_domains: string[];
  current_step: number; status: string; percent: number;
  completed_at: string | null;
  options: { goals: string[]; budgets: string[]; modes: string[];
             weekdays: string[]; research_domains: string[] };
}

export interface SkillQuestion {
  id: string; category: string; difficulty: string;
  prompt: string; options: string[];
}

export interface AnsweredItem {
  sequence: number; category: string; prompt: string; options: string[];
  selected_option_index: number;
}

export interface Attempt {
  id: string; status: string; answered: number;
  min_questions: number; max_questions: number; question_number: number;
  progress_percent: number; theta: number; standard_error: number;
  provisional: boolean; elapsed_seconds: number;
  started_at: string; completed_at: string | null;
  ready_to_submit: boolean; current_question: SkillQuestion | null;
  answered_items: AnsweredItem[];
}

export interface CategoryResult {
  category: string; asked: number; correct: number; percent: number;
  category_theta: number | null; classification: string; low_n: boolean;
}

export interface ReviewItem {
  sequence: number; category: string; difficulty: string | null;
  prompt: string; options: string[]; selected_option_index: number;
  correct_option_index: number | null; is_correct: boolean;
  explanation: string;
}

export interface AssessmentResult {
  attempt_id: string; status: string; score_percent: number | null;
  skill_level: string | null; theta: number; standard_error: number;
  provisional: boolean; total_questions: number | null;
  correct: number | null; incorrect: number;
  categories: CategoryResult[]; strong: string[]; intermediate: string[];
  weak: string[]; started_at: string; completed_at: string | null;
  level_explanation: string; review?: ReviewItem[];
}

export interface Journey {
  onboarding: { status: string; percent: number; current_step: number };
  preferences: { status: string; percent: number; goals: string[];
                 custom_goal: string | null; learning_mode: string | null;
                 budget: string | null; available_days: string[];
                 daily_minutes: number | null; weekly_hours: number | null };
  assessment: { status: string; in_progress_answered: number;
                latest: AssessmentResult | null };
  recent_activity: { title: string; detail: string | null;
                     created_at: string | null }[];
}

export const LEVEL_LABELS: Record<string, string> = {
  MATRIC: "Matric", INTERMEDIATE: "Intermediate", BS: "Bachelor's",
  MPHIL_MS: "MPhil/MS", PHD: "PhD",
};
export const BUDGET_LABELS: Record<string, string> = {
  FREE: "Free resources", LOW: "Low budget", MEDIUM: "Medium budget",
  PREMIUM: "Premium learning",
};
export const MODE_LABELS: Record<string, string> = {
  ONLINE: "Online learning", PHYSICAL: "Physical learning", HYBRID: "Hybrid learning",
};
export const CATEGORY_SHORT: Record<string, string> = {
  "Programming Fundamentals": "Prog", "Object-Oriented Programming": "OOP",
  "Data Structures": "DS", "Algorithms": "Algo",
  "Database Management": "DB", "Web Development": "Web",
  "Computer Networks": "Net", "Operating Systems": "OS",
  "Artificial Intelligence": "AI", "Software Engineering": "SE",
};
