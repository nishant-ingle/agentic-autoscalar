package controller

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	corev1 "k8s.io/api/core/v1"
	"k8s.io/apimachinery/pkg/api/resource"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/runtime"
	k8stesting "k8s.io/client-go/testing"
	metricsv1beta1 "k8s.io/metrics/pkg/apis/metrics/v1beta1"
	metricsfake "k8s.io/metrics/pkg/client/clientset/versioned/fake"
)

func testPod(name string, request string) corev1.Pod {
	return corev1.Pod{ObjectMeta: metav1.ObjectMeta{Name: name}, Spec: corev1.PodSpec{Containers: []corev1.Container{{Name: "app", Resources: corev1.ResourceRequirements{Requests: corev1.ResourceList{corev1.ResourceCPU: resource.MustParse(request)}}}}}}
}
func testMetric(name, usage string, stamp time.Time) *metricsv1beta1.PodMetrics {
	return &metricsv1beta1.PodMetrics{ObjectMeta: metav1.ObjectMeta{Name: name, Namespace: "ns"}, Timestamp: metav1.NewTime(stamp), Containers: []metricsv1beta1.ContainerMetrics{{Name: "app", Usage: corev1.ResourceList{corev1.ResourceCPU: resource.MustParse(usage)}}}}
}

func TestMetricsAPIWeightedUtilization(t *testing.T) {
	now := time.Now()
	api := fakeMetrics(testMetric("a", "100m", now), testMetric("b", "400m", now))
	got, observed, covered, err := metricsAPIUtilization(context.Background(), api, "ns", []corev1.Pod{testPod("a", "200m"), testPod("b", "800m")}, now)
	if err != nil {
		t.Fatal(err)
	}
	if got != 50 {
		t.Fatalf("got %v, want 50", got)
	}
	if !observed.Equal(now) {
		t.Fatalf("observed %s, want %s", observed, now)
	}
	if covered != 2 {
		t.Fatalf("covered %d pods, want 2", covered)
	}
}

func TestMetricsAPIRejectsMissingStaleAndZeroRequest(t *testing.T) {
	now := time.Now()
	for _, tc := range []struct {
		name    string
		pods    []corev1.Pod
		metrics []*metricsv1beta1.PodMetrics
	}{
		{"missing", []corev1.Pod{testPod("a", "100m"), testPod("b", "100m")}, []*metricsv1beta1.PodMetrics{testMetric("a", "10m", now)}},
		{"stale", []corev1.Pod{testPod("a", "100m")}, []*metricsv1beta1.PodMetrics{testMetric("a", "10m", now.Add(-3*time.Minute))}},
		{"zero request", []corev1.Pod{{ObjectMeta: metav1.ObjectMeta{Name: "a"}, Spec: corev1.PodSpec{Containers: []corev1.Container{{Name: "app"}}}}}, []*metricsv1beta1.PodMetrics{testMetric("a", "0m", now)}},
		{"missing cpu quantity", []corev1.Pod{testPod("a", "100m")}, []*metricsv1beta1.PodMetrics{{ObjectMeta: metav1.ObjectMeta{Name: "a", Namespace: "ns"}, Timestamp: metav1.NewTime(now), Containers: []metricsv1beta1.ContainerMetrics{{Name: "app", Usage: corev1.ResourceList{corev1.ResourceMemory: resource.MustParse("10Mi")}}}}}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			api := fakeMetrics(tc.metrics...)
			if _, _, _, err := metricsAPIUtilization(context.Background(), api, "ns", tc.pods, now); err == nil {
				t.Fatal("expected unavailable CPU error")
			}
		})
	}
}

func TestMetricsAPIErrorIsUnavailable(t *testing.T) {
	api := fakeMetrics()
	api.PrependReactor("list", "pods", func(action k8stesting.Action) (bool, runtime.Object, error) {
		return true, nil, fmt.Errorf("metrics server unavailable")
	})
	_, _, covered, err := metricsAPIUtilization(context.Background(), api, "ns", []corev1.Pod{testPod("a", "100m")}, time.Now())
	if err == nil || covered != 0 {
		t.Fatalf("expected metrics API error with 0 covered pods, got coverage=%d err=%v", covered, err)
	}
}

func testMetricsToObjects(items []*metricsv1beta1.PodMetrics) []runtime.Object {
	objects := make([]runtime.Object, len(items))
	for i, item := range items {
		objects[i] = item
	}
	return objects
}

func fakeMetrics(items ...*metricsv1beta1.PodMetrics) *metricsfake.Clientset {
	api := metricsfake.NewSimpleClientset()
	list := &metricsv1beta1.PodMetricsList{}
	for _, item := range items {
		list.Items = append(list.Items, *item)
	}
	api.PrependReactor("list", "pods", func(action k8stesting.Action) (bool, runtime.Object, error) {
		return true, list, nil
	})
	return api
}

func TestPrometheusCPUFallbackValidZeroAndCoverage(t *testing.T) {
	now := time.Now()
	pods := []corev1.Pod{testPod("a", "100m"), testPod("b", "300m")}
	serve := func(body string) (*http.Client, string) {
		s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", "application/json")
			_, _ = w.Write([]byte(body))
		}))
		t.Cleanup(s.Close)
		return s.Client(), s.URL
	}
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`{"status":"success","data":{"result":[{"metric":{"pod":"a"},"value":[` + jsonNumber(now.Unix()) + `,"0"]},{"metric":{"pod":"b"},"value":[` + jsonNumber(now.Unix()) + `,"0"]}]}}`))
	}))
	defer server.Close()
	got, _, err := prometheusCPUUtilization(context.Background(), server.Client(), server.URL, "x", pods, now)
	if err != nil {
		t.Fatal(err)
	}
	if got != 0 {
		t.Fatalf("valid measured zero lost: %v", got)
	}
	if client, url := serve(`{"status":"success","data":{"result":[]}}`); func() bool {
		_, _, err := prometheusCPUUtilization(context.Background(), client, url, "x", pods, now)
		return err != nil
	}() == false {
		t.Fatal("expected missing series error")
	}
	if client, url := serve(`broken`); func() bool {
		_, _, err := prometheusCPUUtilization(context.Background(), client, url, "x", pods, now)
		return err != nil
	}() == false {
		t.Fatal("expected malformed response error")
	}
	partialClient, partialURL := serve(`{"status":"success","data":{"result":[{"metric":{"pod":"a"},"value":[` + jsonNumber(now.Unix()) + `,"1"]}]}}`)
	if _, _, err := prometheusCPUUtilization(context.Background(), partialClient, partialURL, "x", pods, now); err == nil {
		t.Fatal("expected partial pod coverage error")
	}
	staleClient, staleURL := serve(`{"status":"success","data":{"result":[{"metric":{"pod":"a"},"value":[` + jsonNumber(now.Add(-3*time.Minute).Unix()) + `,"1"]},{"metric":{"pod":"b"},"value":[` + jsonNumber(now.Unix()) + `,"1"]}]}}`)
	if _, _, err := prometheusCPUUtilization(context.Background(), staleClient, staleURL, "x", pods, now); err == nil {
		t.Fatal("expected stale sample error")
	}
}

func jsonNumber(v int64) string { b, _ := json.Marshal(v); return string(b) }
